"""
Routers for Natural-Language AI Editing (Agent 3), Playwright Testing (Agent 5),
Agent Execution Logs, and User Daily Usage Allowance.
"""

import asyncio
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.editing_agent import WebsiteEditingAgent
from app.agents.schemas import BuiltPageSpec, QualityTestReport
from app.agents.testing_agent import QualityTestingAgent
from app.database import AsyncSessionLocal, get_db
from app.models.admin import SystemSetting
from app.models.agentic import AgentExecution, AgentExecutionStep, AiEditMessage
from app.models.audit import AuditHistory
from app.models.page import Page
from app.models.project import Project
from app.models.user import User
from app.models.version import PageVersion
from app.services.ai_service import set_telemetry_context
from app.services.memory_service import WebsiteMemoryService
from app.services.usage_service import UsageLimitService
from app.utils.security import get_current_user

router = APIRouter()


class AiEditRequest(BaseModel):
    instruction: str = Field(..., min_length=2, max_length=2000)
    target_slug: str = "home"
    run_playwright: bool = True


class UndoEditRequest(BaseModel):
    target_slug: str = "home"


async def _ensure_owner(project_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession) -> Project:
    res = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    proj = res.scalar_one_or_none()
    if not proj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return proj


@router.get("/usage/me")
async def get_my_usage(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return current user's daily website generation and AI editing allowance."""
    return await UsageLimitService().get_usage_summary(db, current_user.id)


AGENT_DISPLAY_ORDER = (
    ("planner", "Planning Agent"),
    ("builder", "Website Builder Agent"),
    ("editor", "Website Editor Agent"),
    ("seo_geo", "SEO / GEO Agent"),
    ("tester", "Quality Testing Agent"),
)


def _format_test_issues_error(report: QualityTestReport) -> str:
    """Format actionable Playwright failure details for step & execution diagnostics."""
    if report.issues:
        return "; ".join(
            f"[{i.page_slug}/{i.viewport}/{i.category}/{i.severity}] {i.description}"
            + (f" (Fix: {i.recommended_fix})" if i.recommended_fix else "")
            for i in report.issues[:4]
        )[:900]
    if not report.actually_executed:
        return "Playwright browser verification did not execute."
    return f"Quality Testing Agent reported failure across {report.pages_tested} page(s)."


def _extract_step_error_context(
    step: Optional[AgentExecutionStep],
    execution: AgentExecution,
    label: str,
) -> tuple[Optional[str], list[dict]]:
    """Resolve concrete backend/Playwright failure details without generic placeholders."""
    details: list[dict] = []
    if step and isinstance(step.logs, dict):
        raw_issues = step.logs.get("issues")
        if isinstance(raw_issues, list):
            details = [item for item in raw_issues if isinstance(item, dict)][:5]
    if not details and isinstance(execution.result_summary, dict):
        raw_res_issues = execution.result_summary.get("issues")
        if isinstance(raw_res_issues, list):
            details = [item for item in raw_res_issues if isinstance(item, dict)][:5]

    err_msg = step.error_message if step else None
    if not err_msg and step and isinstance(step.logs, dict):
        log_err = step.logs.get("error")
        if isinstance(log_err, str) and log_err.strip():
            err_msg = log_err.strip()
        elif details:
            err_msg = "; ".join(
                f"[{d.get('page_slug', '?')}/{d.get('viewport', 'desktop')}/{d.get('category', 'qa')}] {d.get('description', '')}"
                for d in details[:3]
            )
    if not err_msg and execution.error_message:
        err_msg = execution.error_message
    if not err_msg and isinstance(execution.result_summary, dict):
        reasons = execution.result_summary.get("blocking_reasons")
        if isinstance(reasons, list) and reasons:
            err_msg = "; ".join(str(r) for r in reasons[:3])
    if not err_msg and step is not None:
        err_msg = (
            step.output_summary
            or f"{label} exited with failed status during step {step.step_order} (no additional error detail recorded)."
        )
    return err_msg, details


def aggregate_execution_status(
    execution: Optional[AgentExecution],
    agents_summary: list[dict],
) -> str:
    """
    Canonical terminal & live execution status aggregator:
    - Workflow not started -> 'idle'
    - Workflow still executing -> 'running'
    - Cancelled -> 'cancelled'
    - Any participating/required agent failed -> 'failed'
    - All required agents completed (optional agents intentionally skipped allowed) -> 'completed'
    """
    if execution is None:
        return "idle"
    raw_status = (execution.status or "").lower()
    if raw_status == "cancelled":
        return "cancelled"
    if raw_status == "idle":
        return "idle"

    wf = (execution.workflow_type or "generate").lower()
    participating = {"editor", "tester"} if wf == "edit" else {"planner", "builder", "seo_geo", "tester"}
    part_agents = [a for a in agents_summary if a.get("agent_name") in participating]

    if raw_status in ("pending", "running") or any(a.get("status") == "running" for a in part_agents):
        return "running"

    if any(a.get("status") == "failed" for a in agents_summary) or raw_status == "failed":
        return "failed"

    if part_agents and all(a.get("status") in ("completed", "skipped") for a in part_agents):
        if any(a.get("status") == "completed" for a in part_agents):
            return "completed"

    return raw_status or "completed"


def derive_agent_statuses(execution: Optional[AgentExecution]) -> tuple[list[dict], int]:
    """
    Canonical source of truth mapping an AgentExecution + its AgentExecutionStep rows
    into consistent per-agent states: idle | waiting | running | completed | failed | skipped.
    """
    if execution is None:
        return [
            {
                "agent_name": key,
                "label": label,
                "status": "idle",
                "step_order": None,
                "duration_ms": 0,
                "retry_count": 0,
                "output_summary": None,
                "error_message": None,
                "error_details": [],
                "timestamp": None,
            }
            for key, label in AGENT_DISPLAY_ORDER
        ], 0

    ordered_steps = sorted(
        list(execution.steps or []),
        key=lambda s: (s.step_order, s.created_at or datetime.min.replace(tzinfo=timezone.utc)),
    )
    latest_by_agent: dict[str, AgentExecutionStep] = {}
    attempts_by_agent: dict[str, int] = {}
    for st in ordered_steps:
        latest_by_agent[st.agent_name] = st
        attempts_by_agent[st.agent_name] = attempts_by_agent.get(st.agent_name, 0) + 1

    wf = (execution.workflow_type or "generate").lower()
    participating = {"editor", "tester"} if wf == "edit" else {"planner", "builder", "seo_geo", "tester"}

    summaries: list[dict] = []
    done_units = 0.0
    for key, label in AGENT_DISPLAY_ORDER:
        step = latest_by_agent.get(key)
        if key not in participating and step is None:
            if wf == "edit":
                st_val = "idle"
                note = "Not part of AI Edit workflow."
            else:
                st_val = "skipped"
                note = "Stands by during initial generation (used in AI Chat Editor)."
            summaries.append(
                {
                    "agent_name": key,
                    "label": label,
                    "status": st_val,
                    "step_order": None,
                    "duration_ms": 0,
                    "retry_count": 0,
                    "output_summary": note,
                    "error_message": None,
                    "error_details": [],
                    "timestamp": None,
                }
            )
            continue

        if step is not None:
            st_val = step.status
            retries = max(int(step.retry_count or 0), max(0, attempts_by_agent.get(key, 1) - 1))
            err_msg = None
            err_details: list[dict] = []
            if st_val == "failed":
                err_msg, err_details = _extract_step_error_context(step, execution, label)
            summaries.append(
                {
                    "agent_name": key,
                    "label": label,
                    "status": st_val,
                    "step_order": step.step_order,
                    "duration_ms": int(step.duration_ms or 0),
                    "retry_count": retries,
                    "output_summary": step.output_summary,
                    "error_message": err_msg,
                    "error_details": err_details,
                    "timestamp": step.created_at.isoformat() if step.created_at else None,
                }
            )
        else:
            err_details = []
            if execution.status in ("pending", "running"):
                if execution.current_agent == key:
                    st_val = "running"
                    err_msg = None
                    note = "Executing..."
                else:
                    st_val = "waiting"
                    err_msg = None
                    note = "Waiting for upstream dependency."
            elif execution.status == "failed":
                if execution.current_agent == key:
                    st_val = "failed"
                    err_msg, err_details = _extract_step_error_context(None, execution, label)
                    note = "Failed before step completion."
                else:
                    st_val = "skipped"
                    err_msg = None
                    note = "Not run due to upstream failure."
            else:
                st_val = "skipped"
                err_msg = None
                note = "Bypassed in this execution."

            summaries.append(
                {
                    "agent_name": key,
                    "label": label,
                    "status": st_val,
                    "step_order": None,
                    "duration_ms": 0,
                    "retry_count": 0,
                    "output_summary": note,
                    "error_message": err_msg,
                    "error_details": err_details,
                    "timestamp": execution.completed_at.isoformat() if (st_val == "failed" and execution.completed_at) else None,
                }
            )

        if key in participating:
            if st_val in ("completed", "skipped", "failed"):
                done_units += 1.0
            elif st_val == "running":
                done_units += 0.5

    progress_pct = int(round((done_units / max(1, len(participating))) * 100))
    return summaries, min(100, progress_pct)


def serialize_execution(e: AgentExecution, project_name: Optional[str] = None) -> dict:
    ordered_steps = sorted(
        list(e.steps or []),
        key=lambda s: (s.step_order, s.created_at or datetime.min.replace(tzinfo=timezone.utc)),
    )
    agents_summary, progress_pct = derive_agent_statuses(e)
    effective_status = aggregate_execution_status(e, agents_summary)

    # Ensure top-level execution error_message reflects concrete failure when a required step failed
    effective_error = e.error_message
    if effective_status == "failed" and not effective_error:
        for ag in agents_summary:
            if ag.get("status") == "failed" and ag.get("error_message"):
                effective_error = ag["error_message"]
                break

    tester_summary = next((a for a in agents_summary if a["agent_name"] == "tester"), None)
    wf = (e.workflow_type or "generate").lower()
    retry_mode: Optional[str] = None
    if effective_status == "failed" and e.project_id:
        if tester_summary and tester_summary.get("status") == "failed":
            retry_mode = "retry_tester"
        elif wf == "generate":
            retry_mode = "resume_generation"
    elif effective_status == "cancelled" and wf == "generate" and e.project_id:
        retry_mode = "resume_generation"

    duration_ms = 0
    if e.started_at and e.completed_at:
        duration_ms = max(0, int((e.completed_at - e.started_at).total_seconds() * 1000))
    elif ordered_steps:
        duration_ms = sum(int(s.duration_ms or 0) for s in ordered_steps)

    return {
        "id": str(e.id),
        "project_id": str(e.project_id) if e.project_id else None,
        "project_name": project_name,
        "workflow_type": e.workflow_type,
        "status": effective_status,
        "completion_status": "failed" if effective_status == "failed" else e.completion_status,
        "current_agent": e.current_agent,
        "progress_pct": progress_pct,
        "duration_ms": duration_ms,
        "retry_available": retry_mode is not None,
        "retry_mode": retry_mode,
        "input_prompt": e.input_prompt,
        "result_summary": e.result_summary,
        "error_message": effective_error,
        "started_at": e.started_at.isoformat(),
        "completed_at": e.completed_at.isoformat() if e.completed_at else None,
        "agents_summary": agents_summary,
        "steps": [
            {
                "agent_name": s.agent_name,
                "step_order": s.step_order,
                "status": s.status,
                "input_summary": s.input_summary,
                "output_summary": s.output_summary,
                "error_message": s.error_message,
                "duration_ms": s.duration_ms,
                "retry_count": s.retry_count,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in ordered_steps
        ],
    }


async def _fetch_user_executions_payload(
    db: AsyncSession,
    user_id: uuid.UUID,
    limit: int = 10,
    workflow_type: Optional[str] = None,
) -> list[dict]:
    stmt = (
        select(AgentExecution, Project.name)
        .outerjoin(Project, Project.id == AgentExecution.project_id)
        .options(selectinload(AgentExecution.steps))
        .where(AgentExecution.user_id == user_id)
    )
    if workflow_type and workflow_type in ("generate", "edit", "optimize", "test"):
        stmt = stmt.where(AgentExecution.workflow_type == workflow_type)
    stmt = stmt.order_by(AgentExecution.created_at.desc()).limit(min(limit, 50))
    rows = (await db.execute(stmt)).all()
    return [serialize_execution(exe, project_name=proj_name) for exe, proj_name in rows]


@router.get("/agent-executions")
async def list_user_agent_executions(
    limit: int = 10,
    workflow_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return recent agent executions with canonical per-agent state summaries."""
    return await _fetch_user_executions_payload(db, current_user.id, limit=limit, workflow_type=workflow_type)


@router.get("/agent-executions/stream")
async def stream_user_agent_executions(
    request: Request,
    limit: int = 10,
    workflow_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Server-Sent Events stream pushing real-time AgentExecution & step updates."""
    user_id = current_user.id

    async def event_generator():
        last_digest: Optional[str] = None
        ticks = 0
        yield "retry: 3000\n\n"
        while ticks < 40:
            if await request.is_disconnected():
                break
            try:
                async with AsyncSessionLocal() as session:
                    payload = await _fetch_user_executions_payload(
                        session, user_id, limit=limit, workflow_type=workflow_type
                    )
                encoded = json.dumps(payload, separators=(",", ":"))
                digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
                if digest != last_digest:
                    last_digest = digest
                    yield f"event: executions\ndata: {encoded}\n\n"
                elif ticks % 10 == 0:
                    yield ": heartbeat\n\n"
            except Exception as exc:
                yield f"event: stream_error\ndata: {json.dumps({'detail': str(exc)[:200]})}\n\n"
                break
            ticks += 1
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/projects/{project_id}/agent-executions")
async def list_project_agent_executions(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    proj = await _ensure_owner(project_id, current_user.id, db)
    res = await db.execute(
        select(AgentExecution)
        .options(selectinload(AgentExecution.steps))
        .where(AgentExecution.project_id == project_id)
        .order_by(AgentExecution.created_at.desc())
        .limit(20)
    )
    executions = res.scalars().all()
    return [serialize_execution(e, project_name=proj.name) for e in executions]


@router.get("/projects/{project_id}/ai-edit/history")
async def get_ai_edit_history(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _ensure_owner(project_id, current_user.id, db)
    res = await db.execute(
        select(AiEditMessage)
        .where(AiEditMessage.project_id == project_id)
        .order_by(AiEditMessage.created_at.asc())
    )
    msgs = res.scalars().all()
    return [
        {
            "id": str(m.id),
            "role": m.role,
            "content": m.content,
            "target_slug": m.target_slug,
            "modified_components": m.modified_components or [],
            "version_created": m.version_created,
            "status": m.status,
            "created_at": m.created_at.isoformat(),
        }
        for m in msgs
    ]


@router.post("/projects/{project_id}/ai-edit")
async def ai_edit_website(
    project_id: uuid.UUID,
    payload: AiEditRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Agent 3 (Natural-Language Website Editing Agent):
    Modifies only targeted components/pages, validates with Agent 5 (Playwright),
    saves a PageVersion snapshot, updates WebsiteMemory, and logs chat history.
    Does NOT consume the daily new website generation allowance.
    """
    await _ensure_owner(project_id, current_user.id, db)

    # Check if editor agent is enabled by admin
    setting_res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    setting = setting_res.scalar_one_or_none()
    if setting and isinstance(setting.agent_configs, dict) and not setting.agent_configs.get("editor", True):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI Website Editing Agent is currently disabled by an administrator.",
        )

    # Consume separate AI editing slot (never touches daily website generation allowance)
    await UsageLimitService().consume_edit_slot(db, current_user.id)

    pages_res = await db.execute(select(Page).where(Page.project_id == project_id))
    all_pages = pages_res.scalars().all()
    if not all_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Generate a website first before editing.",
        )

    pages_by_slug = {p.slug: p for p in all_pages}
    editor = WebsiteEditingAgent()
    resolved_slug = editor.detect_target_slug(
        payload.instruction, list(pages_by_slug.keys()), payload.target_slug
    )
    target_page = pages_by_slug.get(resolved_slug) or all_pages[0]

    memory_svc = WebsiteMemoryService()
    mem_ctx = await memory_svc.get_context_dict(db, project_id)

    exe = AgentExecution(
        project_id=project_id,
        user_id=current_user.id,
        workflow_type="edit",
        status="running",
        current_agent="editor",
        input_prompt=payload.instruction,
    )
    db.add(exe)
    await db.flush()
    editor_step = AgentExecutionStep(
        execution_id=exe.id,
        agent_name="editor",
        step_order=1,
        status="running",
        input_summary=payload.instruction[:300],
        output_summary="Applying AI edit...",
    )
    db.add(editor_step)
    await db.commit()
    await db.refresh(exe)
    await db.refresh(target_page)

    active_agent = "editor"
    active_step_order = 1
    active_step = editor_step
    t0 = time.perf_counter()
    test_report = None
    qa_err: Optional[str] = None
    set_telemetry_context("agent_editor", user_id=current_user.id, project_id=project_id, agent_name="editor", reset_generation_calls=True)
    try:
        edit_res = await editor.edit_page(
            instruction=payload.instruction,
            target_slug=target_page.slug,
            current_html=target_page.html_content or "",
            current_css=target_page.css_content or "",
            meta_title=target_page.meta_title,
            meta_description=target_page.meta_description,
            memory_context=mem_ctx,
            available_slugs=list(pages_by_slug.keys()),
        )
        edit_ms = int((time.perf_counter() - t0) * 1000)

        editor_step.status = "completed"
        editor_step.output_summary = edit_res.assistant_summary[:300]
        editor_step.duration_ms = edit_ms
        editor_step.logs = {"provider": edit_res.ai_provider, "model": edit_res.ai_model}

        test_report_dict = None
        if payload.run_playwright and (not setting or not isinstance(setting.agent_configs, dict) or setting.agent_configs.get("tester", True)):
            active_agent = "tester"
            active_step_order = 2
            exe.current_agent = "tester"
            tester_step = AgentExecutionStep(
                execution_id=exe.id,
                agent_name="tester",
                step_order=2,
                status="running",
                input_summary=f"Playwright QA validation on '/{edit_res.target_slug}'",
                output_summary="Running Playwright QA checks...",
            )
            db.add(tester_step)
            active_step = tester_step
            await db.commit()
            t_test = time.perf_counter()
            tester = QualityTestingAgent()
            built_spec = BuiltPageSpec(
                slug=edit_res.target_slug,
                title=edit_res.updated_meta_title or target_page.title,
                html_content=edit_res.updated_html,
                css_content=edit_res.updated_css,
                meta_title=edit_res.updated_meta_title or target_page.meta_title or target_page.title,
                meta_description=edit_res.updated_meta_description or target_page.meta_description or "",
                keywords=target_page.keywords or [],
            )
            known = list(pages_by_slug.keys()) + ([edit_res.target_slug] if edit_res.create_new_page else [])
            test_report = await tester.run_tests([built_spec], known_slugs=known)
            test_report_dict = test_report.model_dump()
            if not test_report.passed:
                qa_err = _format_test_issues_error(test_report)
            tester_step.status = "completed" if test_report.passed else "failed"
            tester_step.output_summary = (
                f"Executed={test_report.actually_executed}, passed={test_report.passed}, issues={test_report.total_issues}"
            )
            tester_step.error_message = qa_err
            tester_step.duration_ms = int((time.perf_counter() - t_test) * 1000)
            tester_step.logs = {
                "issues": [i.model_dump() for i in test_report.issues[:10]],
                "actually_executed": test_report.actually_executed,
                "pages_tested": test_report.pages_tested,
            }
        else:
            db.add(
                AgentExecutionStep(
                    execution_id=exe.id,
                    agent_name="tester",
                    step_order=2,
                    status="skipped",
                    output_summary="Playwright QA skipped for this AI edit.",
                    duration_ms=0,
                )
            )
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {str(exc)}"[:1000] if str(exc) else type(exc).__name__
        try:
            async with AsyncSessionLocal() as err_db:
                failed_exe = (await err_db.execute(select(AgentExecution).where(AgentExecution.id == exe.id))).scalar_one_or_none()
                if failed_exe:
                    now_utc = datetime.now(timezone.utc)
                    failed_exe.status = "failed"
                    failed_exe.completion_status = "failed"
                    failed_exe.current_agent = active_agent
                    failed_exe.error_message = err_msg
                    failed_exe.completed_at = now_utc
                    existing_step = (
                        await err_db.execute(
                            select(AgentExecutionStep).where(
                                AgentExecutionStep.execution_id == exe.id,
                                AgentExecutionStep.step_order == active_step_order,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_step:
                        existing_step.status = "failed"
                        existing_step.output_summary = f"{active_agent} failed during AI edit."
                        existing_step.error_message = err_msg[:900]
                        existing_step.duration_ms = int((time.perf_counter() - t0) * 1000)
                        existing_step.logs = {"error": err_msg, "exception_type": type(exc).__name__}
                    else:
                        err_db.add(
                            AgentExecutionStep(
                                execution_id=exe.id,
                                agent_name=active_agent,
                                step_order=active_step_order,
                                status="failed",
                                input_summary=payload.instruction[:300],
                                output_summary=f"{active_agent} failed during AI edit.",
                                error_message=err_msg[:900],
                                duration_ms=int((time.perf_counter() - t0) * 1000),
                                logs={"error": err_msg, "exception_type": type(exc).__name__},
                            )
                        )
                    await err_db.commit()
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI Edit failed in {active_agent}: {err_msg}",
        ) from exc

    # Save version snapshot, delete page, or create new page
    if edit_res.delete_page:
        page_to_delete = pages_by_slug.get(edit_res.target_slug)
        if page_to_delete:
            await db.delete(page_to_delete)
            await db.flush()
        saved_page = pages_by_slug.get("home") or all_pages[0]
        version_created = saved_page.version_number
    elif edit_res.create_new_page:
        new_page = Page(
            project_id=project_id,
            slug=edit_res.target_slug,
            title=edit_res.new_page_title or edit_res.target_slug.title(),
            html_content=edit_res.updated_html,
            css_content=edit_res.updated_css,
            meta_title=edit_res.updated_meta_title,
            meta_description=edit_res.updated_meta_description,
            keywords=[],
            version_number=1,
        )
        db.add(new_page)
        await db.flush()
        saved_page = new_page
        version_created = 1
    else:
        db.add(
            PageVersion(
                page_id=target_page.id,
                version_number=target_page.version_number,
                html_content=target_page.html_content,
                css_content=target_page.css_content,
                meta_title=target_page.meta_title,
                meta_description=target_page.meta_description,
                change_description=f"AI Edit: {payload.instruction[:120]}",
                created_by=current_user.id,
            )
        )
        target_page.html_content = edit_res.updated_html
        target_page.css_content = edit_res.updated_css
        if edit_res.updated_meta_title:
            target_page.meta_title = edit_res.updated_meta_title
        if edit_res.updated_meta_description:
            target_page.meta_description = edit_res.updated_meta_description
        target_page.version_number += 1
        saved_page = target_page
        version_created = target_page.version_number

    user_msg = AiEditMessage(
        project_id=project_id,
        user_id=current_user.id,
        role="user",
        content=payload.instruction,
        target_slug=saved_page.slug,
        status="applied",
    )
    assistant_msg = AiEditMessage(
        project_id=project_id,
        user_id=current_user.id,
        role="assistant",
        content=edit_res.assistant_summary,
        target_slug=saved_page.slug,
        modified_components=edit_res.modified_components,
        version_created=version_created,
        status="applied",
    )
    db.add(user_msg)
    db.add(assistant_msg)

    await memory_svc.record_edit(
        db=db,
        project_id=project_id,
        instruction=payload.instruction,
        target_slug=saved_page.slug,
        modified_components=edit_res.modified_components,
        design_tokens_patch=edit_res.design_tokens_patch,
    )

    db.add(
        AuditHistory(
            project_id=project_id,
            user_id=current_user.id,
            action="ai_website_edited",
            entity_type="page",
            entity_id=str(saved_page.id),
            new_value={
                "slug": saved_page.slug,
                "version": version_created,
                "components": edit_res.modified_components,
            },
        )
    )

    tester_failed = bool(test_report is not None and not test_report.passed)
    exe.status = "failed" if tester_failed else "completed"
    exe.completion_status = (
        "failed" if tester_failed else ("qa_passed" if (test_report and test_report.passed) else "completed")
    )
    exe.current_agent = "tester" if tester_failed else "completed"
    exe.error_message = qa_err if tester_failed else None
    exe.completed_at = datetime.now(timezone.utc)
    exe.result_summary = {
        "target_slug": saved_page.slug,
        "version_created": version_created,
        "modified_components": edit_res.modified_components,
        "playwright_passed": test_report.passed if test_report else None,
        "playwright_issues": test_report.total_issues if test_report else 0,
        "issues": [i.model_dump() for i in test_report.issues[:5]] if (test_report and test_report.issues) else [],
    }

    await db.commit()
    await db.refresh(saved_page)

    return {
        "message": edit_res.assistant_summary,
        "target_slug": saved_page.slug,
        "version_number": saved_page.version_number,
        "modified_components": edit_res.modified_components,
        "html_content": saved_page.html_content,
        "css_content": saved_page.css_content,
        "meta_title": saved_page.meta_title,
        "meta_description": saved_page.meta_description,
        "test_report": test_report_dict,
    }


@router.post("/projects/{project_id}/ai-edit/undo")
async def undo_ai_edit(
    project_id: uuid.UUID,
    payload: UndoEditRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Restore the most recent PageVersion snapshot for the given slug."""
    await _ensure_owner(project_id, current_user.id, db)
    page_res = await db.execute(
        select(Page).where(Page.project_id == project_id, Page.slug == payload.target_slug)
    )
    page = page_res.scalar_one_or_none()
    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")

    ver_res = await db.execute(
        select(PageVersion)
        .where(PageVersion.page_id == page.id)
        .order_by(PageVersion.version_number.desc())
        .limit(1)
    )
    prev = ver_res.scalar_one_or_none()
    if not prev:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No previous version available to undo.",
        )

    db.add(
        PageVersion(
            page_id=page.id,
            version_number=page.version_number,
            html_content=page.html_content,
            css_content=page.css_content,
            meta_title=page.meta_title,
            meta_description=page.meta_description,
            change_description=f"Snapshot before undo to v{prev.version_number}",
            created_by=current_user.id,
        )
    )
    page.html_content = prev.html_content
    page.css_content = prev.css_content
    page.meta_title = prev.meta_title
    page.meta_description = prev.meta_description
    page.version_number += 1

    db.add(
        AiEditMessage(
            project_id=project_id,
            user_id=current_user.id,
            role="assistant",
            content=f"Reverted '{page.slug}' to previous version v{prev.version_number} (saved as v{page.version_number}).",
            target_slug=page.slug,
            modified_components=["undo"],
            version_created=page.version_number,
            status="applied",
        )
    )
    await db.commit()
    await db.refresh(page)
    return {
        "message": f"Reverted '{page.slug}' to v{prev.version_number}.",
        "version_number": page.version_number,
        "html_content": page.html_content,
        "css_content": page.css_content,
    }


@router.post("/agent-executions/{execution_id}/retry")
async def retry_failed_execution_step(
    execution_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retry Quality Testing Agent validation on a failed execution while preserving
    prior step history, updating tester & overall status dynamically from running -> completed|failed.
    """
    res = await db.execute(
        select(AgentExecution)
        .options(selectinload(AgentExecution.steps))
        .where(AgentExecution.id == execution_id, AgentExecution.user_id == current_user.id)
    )
    exe = res.scalar_one_or_none()
    if not exe:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent execution not found")
    if not exe.project_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Execution has no associated project to retry.")

    proj = await _ensure_owner(exe.project_id, current_user.id, db)
    proj_name = proj.name
    agents_summary, _ = derive_agent_statuses(exe)
    tester_summary = next((a for a in agents_summary if a["agent_name"] == "tester"), None)
    if not tester_summary or tester_summary.get("status") != "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only executions with a failed Quality Testing Agent step support direct test retry.",
        )

    pages_res = await db.execute(select(Page).where(Page.project_id == exe.project_id).order_by(Page.slug))
    all_pages = pages_res.scalars().all()
    if not all_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No generated pages found to test.",
        )

    next_order = max((int(s.step_order or 0) for s in (exe.steps or [])), default=0) + 1
    next_retry = sum(1 for s in (exe.steps or []) if s.agent_name == "tester")

    exe.status = "running"
    exe.completion_status = "running"
    exe.current_agent = "tester"
    exe.error_message = None
    exe.completed_at = None

    retry_step = AgentExecutionStep(
        execution_id=exe.id,
        agent_name="tester",
        step_order=next_order,
        status="running",
        retry_count=next_retry,
        input_summary=f"Retry #{next_retry} of Playwright Quality Testing Agent validation",
        output_summary="Running Playwright QA retry...",
    )
    db.add(retry_step)
    await db.commit()
    await db.refresh(retry_step)

    target_slug = (exe.result_summary or {}).get("target_slug") if isinstance(exe.result_summary, dict) else None
    if (exe.workflow_type or "").lower() == "edit" and target_slug:
        pages_to_test = [p for p in all_pages if p.slug == target_slug] or all_pages
    else:
        pages_to_test = all_pages

    specs = [
        BuiltPageSpec(
            slug=p.slug,
            title=p.title,
            html_content=p.html_content or "",
            css_content=p.css_content or "",
            meta_title=p.meta_title or p.title,
            meta_description=p.meta_description or "",
            keywords=p.keywords or [],
        )
        for p in pages_to_test
    ]

    t_retry = time.perf_counter()
    try:
        tester = QualityTestingAgent()
        report = await tester.run_tests(specs, known_slugs=[p.slug for p in all_pages])
        retry_ms = int((time.perf_counter() - t_retry) * 1000)
        qa_err = _format_test_issues_error(report) if not report.passed else None

        retry_step.status = "completed" if report.passed else "failed"
        retry_step.output_summary = f"Executed={report.actually_executed}, passed={report.passed}, issues={report.total_issues}"
        retry_step.error_message = qa_err
        retry_step.duration_ms = retry_ms
        retry_step.logs = {
            "issues": [i.model_dump() for i in report.issues[:10]],
            "actually_executed": report.actually_executed,
            "pages_tested": report.pages_tested,
        }

        exe.status = "completed" if report.passed else "failed"
        exe.completion_status = "qa_passed" if report.passed else "failed"
        exe.current_agent = "completed" if report.passed else "tester"
        exe.error_message = qa_err
        exe.completed_at = datetime.now(timezone.utc)
        summary_dict = dict(exe.result_summary or {})
        summary_dict.update(
            {
                "playwright_executed": report.actually_executed,
                "playwright_passed": report.passed,
                "playwright_issues": report.total_issues,
                "issues": [i.model_dump() for i in report.issues[:5]] if report.issues else [],
                "retried_at": exe.completed_at.isoformat(),
            }
        )
        exe.result_summary = summary_dict
        await db.commit()
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {str(exc)}"[:900] if str(exc) else type(exc).__name__
        retry_step.status = "failed"
        retry_step.output_summary = "Playwright QA retry threw an unhandled exception."
        retry_step.error_message = err_msg
        retry_step.duration_ms = int((time.perf_counter() - t_retry) * 1000)
        retry_step.logs = {"error": err_msg, "exception_type": type(exc).__name__}
        exe.status = "failed"
        exe.completion_status = "failed"
        exe.current_agent = "tester"
        exe.error_message = err_msg
        exe.completed_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Tester retry failed: {err_msg}",
        ) from exc

    refreshed = (
        await db.execute(
            select(AgentExecution)
            .execution_options(populate_existing=True)
            .options(selectinload(AgentExecution.steps))
            .where(AgentExecution.id == execution_id)
        )
    ).scalar_one()
    return serialize_execution(refreshed, project_name=proj_name)


@router.post("/projects/{project_id}/test")
async def run_playwright_quality_test(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run Agent 5 (Playwright Quality Testing Agent) on demand for all project pages."""
    await _ensure_owner(project_id, current_user.id, db)
    pages_res = await db.execute(select(Page).where(Page.project_id == project_id))
    pages = pages_res.scalars().all()
    if not pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No generated pages found to test.",
        )

    specs = [
        BuiltPageSpec(
            slug=p.slug,
            title=p.title,
            html_content=p.html_content or "",
            css_content=p.css_content or "",
            meta_title=p.meta_title or p.title,
            meta_description=p.meta_description or "",
            keywords=p.keywords or [],
        )
        for p in pages
    ]
    tester = QualityTestingAgent()
    report = await tester.run_tests(specs, known_slugs=[p.slug for p in pages])
    return report.model_dump()
