"""
Admin AI Infrastructure Router (`/admin/ai-infrastructure`):
- Gemini Multi-Key Manager & Project Quota Pools (AES-256-GCM encrypted at rest, masked in API)
- Gemini Token Budget Controller (daily/monthly targets, monetary budgets, thresholds, emergency switch)
- AI Usage & Cost Analytics (daily/weekly/monthly, by agent/model/project/user, CSV export)
- Failover & Provider Health Events
"""

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.admin import AdminActivityLog, ApiTelemetryLog
from app.models.agentic import AgentExecution
from app.models.ai_infrastructure import AiFailoverEvent, GeminiApiKey, GeminiProject
from app.models.user import User
from app.services.budget_controller import BudgetController
from app.services.gemini_key_manager import GeminiKeyManager
from app.utils.security import require_admin

router = APIRouter()


def _audit(
    db: AsyncSession,
    admin: User,
    action: str,
    target_type: str,
    target_id: Optional[str],
    details: dict[str, Any],
    request: Request,
) -> None:
    ip = request.client.host if request.client else None
    db.add(
        AdminActivityLog(
            admin_id=admin.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            status="success",
            ip_address=ip,
        )
    )


def _serialize_key(k: GeminiApiKey) -> dict[str, Any]:
    return {
        "id": str(k.id),
        "project_id": str(k.project_id),
        "project_identifier": k.project.project_identifier if k.project else None,
        "project_display_name": k.project.display_name if k.project else None,
        "project_health_status": k.project.health_status if k.project else "unknown",
        "project_cooldown_until": k.project.cooldown_until.isoformat() if (k.project and k.project.cooldown_until) else None,
        "label": k.label,
        "masked_key": k.masked_key,
        "key_version": k.key_version,
        "priority": k.priority,
        "is_enabled": k.is_enabled,
        "preferred_model": k.preferred_model,
        "last_success_at": k.last_success_at.isoformat() if k.last_success_at else None,
        "last_failure_at": k.last_failure_at.isoformat() if k.last_failure_at else None,
        "last_error_category": k.last_error_category,
        "last_error_message": k.last_error_message,
        "total_requests": k.total_requests,
        "total_tokens": k.total_tokens,
        "created_at": k.created_at.isoformat(),
    }


def _serialize_project(p: GeminiProject) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "project_identifier": p.project_identifier,
        "display_name": p.display_name,
        "priority": p.priority,
        "is_enabled": p.is_enabled,
        "health_status": p.health_status,
        "preferred_model": p.preferred_model,
        "cooldown_until": p.cooldown_until.isoformat() if p.cooldown_until else None,
        "last_success_at": p.last_success_at.isoformat() if p.last_success_at else None,
        "last_failure_at": p.last_failure_at.isoformat() if p.last_failure_at else None,
        "last_health_check_at": p.last_health_check_at.isoformat() if p.last_health_check_at else None,
        "last_error_category": p.last_error_category,
        "last_error_message": p.last_error_message,
        "observed_requests": p.observed_requests,
        "observed_tokens": p.observed_tokens,
        "key_count": len(p.keys) if p.keys else 0,
    }


class CreateKeyPayload(BaseModel):
    label: str = Field(..., min_length=2, max_length=120)
    api_key: str = Field(..., min_length=10, max_length=256)
    project_identifier: str = Field(..., min_length=2, max_length=120)
    project_display_name: Optional[str] = Field(default=None, max_length=160)
    priority: int = Field(default=10, ge=1, le=1000)
    preferred_model: Optional[str] = Field(default="gemini-1.5-flash", max_length=100)
    is_enabled: bool = True


class UpdateKeyPayload(BaseModel):
    label: Optional[str] = Field(default=None, min_length=2, max_length=120)
    priority: Optional[int] = Field(default=None, ge=1, le=1000)
    preferred_model: Optional[str] = Field(default=None, max_length=100)
    is_enabled: Optional[bool] = None


class UpdateProjectPayload(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=160)
    priority: Optional[int] = Field(default=None, ge=1, le=1000)
    preferred_model: Optional[str] = Field(default=None, max_length=100)
    is_enabled: Optional[bool] = None


class UpdateBudgetPayload(BaseModel):
    daily_token_target: Optional[int] = Field(default=None, ge=0)
    monthly_token_target: Optional[int] = Field(default=None, ge=0)
    daily_monetary_budget_usd: Optional[float] = Field(default=None, ge=0.0)
    monthly_monetary_budget_usd: Optional[float] = Field(default=None, ge=0.0)
    is_free_tier: Optional[bool] = None
    normal_threshold_pct: Optional[int] = Field(default=None, ge=1, le=100)
    warning_threshold_pct: Optional[int] = Field(default=None, ge=1, le=100)
    critical_threshold_pct: Optional[int] = Field(default=None, ge=1, le=100)
    hard_limit_enabled: Optional[bool] = None
    emergency_disable_gemini: Optional[bool] = None
    max_gemini_calls_per_generation: Optional[int] = Field(default=None, ge=0, le=50)
    max_gemini_calls_per_user_daily: Optional[int] = Field(default=None, ge=0, le=1000)
    load_balance_projects: Optional[bool] = None
    per_agent_token_targets: Optional[dict[str, int]] = None
    model_pricing_usd_per_1m: Optional[dict[str, dict[str, float]]] = None


@router.get("/overview")
async def get_ai_infrastructure_overview(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    now = datetime.now(timezone.utc)
    projects = (
        await db.execute(select(GeminiProject).options(selectinload(GeminiProject.keys)))
    ).scalars().all()
    keys = (await db.execute(select(GeminiApiKey))).scalars().all()

    healthy_projects = sum(1 for p in projects if p.is_enabled and p.health_status == "healthy")
    cooldown_projects = sum(
        1
        for p in projects
        if p.cooldown_until and (p.cooldown_until if p.cooldown_until.tzinfo else p.cooldown_until.replace(tzinfo=timezone.utc)) > now
    )
    attention_projects = sum(
        1 for p in projects if p.health_status in ("auth_error", "quota_exhausted", "unavailable")
    )

    budget_ctrl = BudgetController()
    cfg = await budget_ctrl.get_or_create_config(db)
    totals = await budget_ctrl.get_usage_totals(db)
    level, util_pct = budget_ctrl.evaluate_threshold_level(cfg, totals)

    ollama_reqs = int(
        (
            await db.execute(
                select(func.count(ApiTelemetryLog.id)).where(ApiTelemetryLog.provider == "ollama")
            )
        ).scalar_one()
        or 0
    )
    total_ai_reqs = int(
        (await db.execute(select(func.count(ApiTelemetryLog.id)))).scalar_one() or 0
    )
    local_workload_pct = round((ollama_reqs / total_ai_reqs) * 100.0, 1) if total_ai_reqs > 0 else 0.0

    succ_gens = int(
        (
            await db.execute(
                select(func.count(AgentExecution.id)).where(
                    AgentExecution.workflow_type == "generate",
                    AgentExecution.status == "completed",
                )
            )
        ).scalar_one()
        or 0
    )
    fail_gens = int(
        (
            await db.execute(
                select(func.count(AgentExecution.id)).where(
                    AgentExecution.workflow_type == "generate",
                    AgentExecution.status == "failed",
                )
            )
        ).scalar_one()
        or 0
    )

    await db.commit()
    return {
        "total_gemini_keys": len(keys),
        "unique_gemini_projects": len(projects),
        "healthy_projects": healthy_projects,
        "projects_in_cooldown": cooldown_projects,
        "projects_requiring_attention": attention_projects,
        "ollama_requests": ollama_reqs,
        "total_ai_requests": total_ai_reqs,
        "local_workload_pct": local_workload_pct,
        "successful_generations": succ_gens,
        "failed_generations": fail_gens,
        "budget_level": level,
        "budget_utilization_pct": util_pct,
        "is_free_tier": cfg.is_free_tier,
        "emergency_disable_gemini": cfg.emergency_disable_gemini,
        **totals,
    }


@router.get("/keys")
async def list_gemini_keys(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = (
        await db.execute(
            select(GeminiApiKey)
            .options(selectinload(GeminiApiKey.project))
            .order_by(GeminiApiKey.priority.asc(), GeminiApiKey.created_at.desc())
        )
    ).scalars().all()
    return {"items": [_serialize_key(r) for r in rows]}


@router.post("/keys", status_code=status.HTTP_201_CREATED)
async def add_gemini_key(
    payload: CreateKeyPayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    mgr = GeminiKeyManager()
    row = await mgr.add_key(
        db,
        label=payload.label,
        api_key=payload.api_key,
        project_identifier=payload.project_identifier,
        project_display_name=payload.project_display_name,
        priority=payload.priority,
        preferred_model=payload.preferred_model,
        is_enabled=payload.is_enabled,
        created_by=admin.id,
    )
    _audit(
        db,
        admin,
        "gemini_key_add",
        "gemini_api_key",
        str(row.id),
        {"label": row.label, "masked_key": row.masked_key, "project_identifier": payload.project_identifier},
        request,
    )
    await db.commit()
    loaded = (
        await db.execute(
            select(GeminiApiKey).options(selectinload(GeminiApiKey.project)).where(GeminiApiKey.id == row.id)
        )
    ).scalar_one()
    return _serialize_key(loaded)


@router.patch("/keys/{key_id}")
async def update_gemini_key(
    key_id: uuid.UUID,
    payload: UpdateKeyPayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = (
        await db.execute(
            select(GeminiApiKey).options(selectinload(GeminiApiKey.project)).where(GeminiApiKey.id == key_id)
        )
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Gemini key not found.")

    if payload.label is not None:
        row.label = payload.label.strip()
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.preferred_model is not None:
        row.preferred_model = payload.preferred_model.strip()
    if payload.is_enabled is not None:
        row.is_enabled = payload.is_enabled

    _audit(
        db,
        admin,
        "gemini_key_update",
        "gemini_api_key",
        str(row.id),
        {"label": row.label, "priority": row.priority, "is_enabled": row.is_enabled},
        request,
    )
    await db.commit()
    return _serialize_key(row)


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_gemini_key(
    key_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = (await db.execute(select(GeminiApiKey).where(GeminiApiKey.id == key_id))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Gemini key not found.")
    _audit(
        db,
        admin,
        "gemini_key_delete",
        "gemini_api_key",
        str(row.id),
        {"label": row.label, "masked_key": row.masked_key},
        request,
    )
    await db.delete(row)
    await db.commit()


@router.post("/keys/{key_id}/test")
async def test_gemini_key(
    key_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    mgr = GeminiKeyManager()
    try:
        res = await mgr.test_key(db, key_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _audit(db, admin, "gemini_key_test", "gemini_api_key", str(key_id), {"ok": res["ok"]}, request)
    await db.commit()
    return res


@router.post("/keys/rotate-master")
async def rotate_master_encryption_keys(
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rotated = await GeminiKeyManager().rotate_master_keys(db)
    _audit(db, admin, "gemini_master_key_rotate", "gemini_api_key", None, {"rotated_count": rotated}, request)
    await db.commit()
    return {"rotated_count": rotated}


@router.get("/projects")
async def list_gemini_projects(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = (
        await db.execute(
            select(GeminiProject)
            .options(selectinload(GeminiProject.keys))
            .order_by(GeminiProject.priority.asc())
        )
    ).scalars().all()
    return {"items": [_serialize_project(p) for p in rows]}


@router.patch("/projects/{project_id}")
async def update_gemini_project(
    project_id: uuid.UUID,
    payload: UpdateProjectPayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    proj = (
        await db.execute(
            select(GeminiProject).options(selectinload(GeminiProject.keys)).where(GeminiProject.id == project_id)
        )
    ).scalar_one_or_none()
    if not proj:
        raise HTTPException(status_code=404, detail="Gemini project not found.")
    if payload.display_name is not None:
        proj.display_name = payload.display_name.strip()
    if payload.priority is not None:
        proj.priority = payload.priority
    if payload.preferred_model is not None:
        proj.preferred_model = payload.preferred_model.strip()
    if payload.is_enabled is not None:
        proj.is_enabled = payload.is_enabled
        if not payload.is_enabled:
            proj.health_status = "disabled"
        elif proj.health_status == "disabled":
            proj.health_status = "unknown"
    _audit(
        db,
        admin,
        "gemini_project_update",
        "gemini_project",
        str(proj.id),
        {"project_identifier": proj.project_identifier, "is_enabled": proj.is_enabled, "priority": proj.priority},
        request,
    )
    await db.commit()
    return _serialize_project(proj)


@router.post("/projects/{project_id}/reset-cooldown")
async def reset_project_cooldown(
    project_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    proj = (
        await db.execute(
            select(GeminiProject).options(selectinload(GeminiProject.keys)).where(GeminiProject.id == project_id)
        )
    ).scalar_one_or_none()
    if not proj:
        raise HTTPException(status_code=404, detail="Gemini project not found.")
    await GeminiKeyManager()._clear_project_redis_cooldown(proj.project_identifier)
    proj.cooldown_until = None
    proj.health_status = "unknown"
    proj.last_error_category = None
    proj.last_error_message = None
    _audit(
        db,
        admin,
        "gemini_project_reset_cooldown",
        "gemini_project",
        str(proj.id),
        {"project_identifier": proj.project_identifier},
        request,
    )
    await db.commit()
    return _serialize_project(proj)


@router.get("/budget")
async def get_budget_config(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ctrl = BudgetController()
    cfg = await ctrl.get_or_create_config(db)
    totals = await ctrl.get_usage_totals(db)
    level, pct = ctrl.evaluate_threshold_level(cfg, totals)
    await db.commit()
    return {
        "config": {
            "daily_token_target": cfg.daily_token_target,
            "monthly_token_target": cfg.monthly_token_target,
            "daily_monetary_budget_usd": cfg.daily_monetary_budget_usd,
            "monthly_monetary_budget_usd": cfg.monthly_monetary_budget_usd,
            "is_free_tier": cfg.is_free_tier,
            "normal_threshold_pct": cfg.normal_threshold_pct,
            "warning_threshold_pct": cfg.warning_threshold_pct,
            "critical_threshold_pct": cfg.critical_threshold_pct,
            "hard_limit_enabled": cfg.hard_limit_enabled,
            "emergency_disable_gemini": cfg.emergency_disable_gemini,
            "max_gemini_calls_per_generation": cfg.max_gemini_calls_per_generation,
            "max_gemini_calls_per_user_daily": cfg.max_gemini_calls_per_user_daily,
            "load_balance_projects": cfg.load_balance_projects,
            "per_agent_token_targets": cfg.per_agent_token_targets or {},
            "model_pricing_usd_per_1m": cfg.model_pricing_usd_per_1m or {},
        },
        "usage": totals,
        "level": level,
        "utilization_pct": pct,
    }


@router.put("/budget")
async def update_budget_config(
    payload: UpdateBudgetPayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ctrl = BudgetController()
    cfg = await ctrl.get_or_create_config(db)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(cfg, field, val)
    cfg.updated_by = admin.id
    _audit(
        db,
        admin,
        "ai_budget_update",
        "ai_budget_config",
        "1",
        payload.model_dump(exclude_none=True),
        request,
    )
    await db.commit()
    return await get_budget_config(db=db, admin=admin)


@router.get("/analytics")
async def get_ai_analytics(
    period: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    now = datetime.now(timezone.utc)
    days = 1 if period == "daily" else (7 if period == "weekly" else 30)
    since = now - timedelta(days=days)

    logs = (
        await db.execute(
            select(ApiTelemetryLog)
            .where(ApiTelemetryLog.created_at >= since)
            .order_by(ApiTelemetryLog.created_at.asc())
        )
    ).scalars().all()

    failovers = (
        await db.execute(
            select(AiFailoverEvent).where(AiFailoverEvent.created_at >= since)
        )
    ).scalars().all()

    by_day: dict[str, dict[str, Any]] = {}
    by_agent: dict[str, dict[str, Any]] = {}
    by_model: dict[str, dict[str, Any]] = {}
    by_provider: dict[str, dict[str, Any]] = {}
    by_user: dict[str, dict[str, Any]] = {}

    for l in logs:
        day_key = l.created_at.strftime("%Y-%m-%d")
        d = by_day.setdefault(
            day_key,
            {"date": day_key, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "gemini_calls": 0, "ollama_calls": 0},
        )
        d["input_tokens"] += l.prompt_tokens or 0
        d["output_tokens"] += l.completion_tokens or 0
        d["total_tokens"] += l.total_tokens or ((l.prompt_tokens or 0) + (l.completion_tokens or 0))
        if l.provider == "gemini":
            d["gemini_calls"] += 1
        elif l.provider == "ollama":
            d["ollama_calls"] += 1

        ag = l.agent_name or l.operation
        ab = by_agent.setdefault(ag, {"agent": ag, "requests": 0, "tokens": 0, "cost_usd": 0.0})
        ab["requests"] += 1
        ab["tokens"] += l.total_tokens or ((l.prompt_tokens or 0) + (l.completion_tokens or 0))
        ab["cost_usd"] = round(ab["cost_usd"] + float(l.estimated_cost_usd or 0.0), 6)

        mb = by_model.setdefault(l.model, {"model": l.model, "provider": l.provider, "requests": 0, "tokens": 0})
        mb["requests"] += 1
        mb["tokens"] += l.total_tokens or ((l.prompt_tokens or 0) + (l.completion_tokens or 0))

        pb = by_provider.setdefault(l.provider, {"provider": l.provider, "requests": 0, "failed": 0, "latency_sum": 0})
        pb["requests"] += 1
        pb["failed"] += 1 if l.status == "failed" else 0
        pb["latency_sum"] += l.response_time_ms

        if l.user_id:
            uid = str(l.user_id)
            ub = by_user.setdefault(uid, {"user_id": uid, "requests": 0, "tokens": 0})
            ub["requests"] += 1
            ub["tokens"] += l.total_tokens or ((l.prompt_tokens or 0) + (l.completion_tokens or 0))

    provider_summary = [
        {
            "provider": v["provider"],
            "requests": v["requests"],
            "failed": v["failed"],
            "failure_rate_pct": round((v["failed"] / v["requests"]) * 100.0, 2) if v["requests"] else 0.0,
            "avg_latency_ms": round(v["latency_sum"] / v["requests"], 1) if v["requests"] else 0.0,
        }
        for v in by_provider.values()
    ]

    return {
        "period": period,
        "total_requests": len(logs),
        "failover_count": len(failovers),
        "daily_series": list(by_day.values()),
        "by_agent": list(by_agent.values()),
        "by_model": list(by_model.values()),
        "by_provider": provider_summary,
        "by_user": sorted(by_user.values(), key=lambda x: x["tokens"], reverse=True)[:15],
    }


@router.get("/analytics/export")
async def export_ai_analytics_csv(
    period: str = Query(default="monthly", pattern="^(daily|weekly|monthly)$"),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    analytics = await get_ai_analytics(period=period, db=db, admin=admin)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "input_tokens", "output_tokens", "total_tokens", "gemini_calls", "ollama_calls"])
    for row in analytics["daily_series"]:
        writer.writerow([
            row["date"],
            row["input_tokens"],
            row["output_tokens"],
            row["total_tokens"],
            row["gemini_calls"],
            row["ollama_calls"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=websiteforge-ai-usage-{period}.csv"},
    )


@router.get("/failover-events")
async def list_failover_events(
    limit: int = Query(default=50, ge=1, le=200),
    event_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = select(AiFailoverEvent).order_by(AiFailoverEvent.created_at.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(AiFailoverEvent.event_type == event_type)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": str(r.id),
                "event_type": r.event_type,
                "source_provider": r.source_provider,
                "source_project_identifier": r.source_project_identifier,
                "target_provider": r.target_provider,
                "target_project_identifier": r.target_project_identifier,
                "task_type": r.task_type,
                "agent_name": r.agent_name,
                "error_category": r.error_category,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
