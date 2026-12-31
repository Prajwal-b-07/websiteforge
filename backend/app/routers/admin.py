import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, text
from app.config import settings
from app.database import get_db
from app.models.user import User, UserRole
from app.models.project import Project, ProjectStatus
from app.models.page import Page
from app.models.version import PageVersion
from app.models.analysis import AnalysisReport, Issue, ReportType
from app.models.admin import (
    AdminActivityLog,
    ApiTelemetryLog,
    SupportTicket,
    SystemSetting,
    Theme,
)
from app.models.agentic import (
    AgentEvaluation,
    AgentExecution,
    AgentExecutionStep,
    DailyUsageRecord,
)
from app.services.evaluation_service import EvaluationService
from app.routers.auth import admin_login as auth_admin_login, admin_logout as auth_admin_logout
from app.schemas.auth import Token, UserLogin
from app.schemas.admin import (
    AdminActivityLogResponse,
    AdminUserDetail,
    AdminUserItem,
    AdminUserUpdate,
    AdminWebsiteDetail,
    AdminWebsiteItem,
    AdminWebsiteUpdate,
    SupportTicketResponse,
    SupportTicketUpdate,
    SystemSettingsResponse,
    SystemSettingsUpdate,
    ThemeCreate,
    ThemeResponse,
    ThemeUpdate,
)
from app.utils.security import require_admin

router = APIRouter()

SEO_RULE_IDS = {
    "TITLE_LENGTH",
    "META_DESC",
    "H1_COUNT",
    "HEADING_SKIP",
    "IMG_ALT",
    "SCHEMA_MISSING",
    "INTERNAL_LINKS",
    "VIEWPORT",
}
GEO_RULE_IDS = {
    "ANSWER_FIRST",
    "ENTITY_CLARITY",
    "CONSISTENCY",
    "FAQ_COVERAGE",
    "SOURCE_CUES",
    "STRUCTURE",
}


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


async def _commit_safely(db: AsyncSession) -> None:
    commit = getattr(db, "commit", None)
    if callable(commit):
        await commit()


def _log_admin_action(
    db: AsyncSession,
    admin: User,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    log_status: str = "success",
    ip_address: Optional[str] = None,
) -> None:
    db.add(
        AdminActivityLog(
            admin_id=admin.id,
            admin_email=admin.email,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            status=log_status,
            ip_address=ip_address,
        )
    )


async def _count_active_admins(db: AsyncSession) -> int:
    res = await db.execute(
        select(func.count(User.id)).where(
            User.role == UserRole.ADMIN.value,
            User.is_active.is_(True),
        )
    )
    return int(res.scalar_one() or 0)


async def _get_or_create_settings(db: AsyncSession) -> SystemSetting:
    res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    row = res.scalar_one_or_none()
    if isinstance(row, SystemSetting):
        return row
    row = SystemSetting(
        id=1,
        app_name="WebsiteForge",
        maintenance_mode=False,
        registration_enabled=True,
        ai_model=settings.GEMINI_MODEL,
        api_rate_limit_per_hour=100,
        max_projects_per_user=25,
        max_upload_mb=10,
        ai_alert_threshold_pct=15,
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return row


# --- Auth aliases ---

@router.post("/login", response_model=Token)
async def admin_login_alias(
    user_in: UserLogin,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Alias for POST /auth/admin/login."""
    return await auth_admin_login(user_in=user_in, request=request, db=db)


@router.post("/logout")
async def admin_logout_alias(
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Alias for POST /auth/admin/logout."""
    return await auth_admin_logout(request=request, db=db, admin=admin)


# --- Dashboard Stats ---

@router.get("/stats")
async def get_admin_stats(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Return real platform counts, averages, 14-day time-series, and recent activity."""
    counts_row = (
        await db.execute(
            select(
                select(func.count(User.id)).scalar_subquery().label("total_users"),
                select(func.count(User.id)).where(User.is_active.is_(True)).scalar_subquery().label("active_users"),
                select(func.count(Project.id)).scalar_subquery().label("total_projects"),
                select(func.count(Project.id)).where(Project.status == ProjectStatus.published).scalar_subquery().label("published_projects"),
                select(func.count(Project.id)).where(Project.is_archived.is_(True)).scalar_subquery().label("archived_projects"),
                select(func.count(Page.id)).scalar_subquery().label("total_pages"),
                select(func.count(AnalysisReport.id)).scalar_subquery().label("total_analyses"),
                select(func.count(ApiTelemetryLog.id)).scalar_subquery().label("total_ai_requests"),
                select(func.count(ApiTelemetryLog.id)).where(ApiTelemetryLog.status == "failed").scalar_subquery().label("failed_ai_requests"),
            )
        )
    ).one()
    total_users = int(counts_row.total_users or 0)
    active_users = int(counts_row.active_users or 0)
    total_projects = int(counts_row.total_projects or 0)
    published_projects = int(counts_row.published_projects or 0)
    archived_projects = int(counts_row.archived_projects or 0)
    total_pages = int(counts_row.total_pages or 0)
    total_analyses = int(counts_row.total_analyses or 0)
    total_ai_requests = int(counts_row.total_ai_requests or 0)
    failed_ai_requests = int(counts_row.failed_ai_requests or 0)
    open_support_tickets = int(
        (
            await db.execute(
                select(func.count(SupportTicket.id)).where(
                    SupportTicket.status.in_(["open", "in_progress"])
                )
            )
        ).scalar_one()
        or 0
    )

    avg_seo = (
        await db.execute(
            select(func.avg(AnalysisReport.seo_score)).where(AnalysisReport.seo_score.is_not(None))
        )
    ).scalar_one()
    avg_geo = (
        await db.execute(
            select(func.avg(AnalysisReport.geo_score)).where(AnalysisReport.geo_score.is_not(None))
        )
    ).scalar_one()
    avg_quality = (
        await db.execute(
            select(func.avg(AnalysisReport.quality_score)).where(
                AnalysisReport.quality_score.is_not(None)
            )
        )
    ).scalar_one()

    # 14-day time-series buckets
    now = datetime.now(timezone.utc)
    start_day = (now - timedelta(days=13)).replace(hour=0, minute=0, second=0, microsecond=0)
    days = [(start_day + timedelta(days=i)).date().isoformat() for i in range(14)]
    buckets: dict[str, dict[str, Any]] = {
        d: {"date": d, "registrations": 0, "websites": 0, "analyses": 0, "ai_requests": 0}
        for d in days
    }

    for model, key in (
        (User, "registrations"),
        (Project, "websites"),
        (AnalysisReport, "analyses"),
        (ApiTelemetryLog, "ai_requests"),
    ):
        rows = (
            await db.execute(select(model.created_at).where(model.created_at >= start_day))
        ).scalars().all()
        for dt in rows:
            if dt:
                d_str = dt.date().isoformat()
                if d_str in buckets:
                    buckets[d_str][key] += 1

    recent_users = (
        await db.execute(select(User).order_by(User.created_at.desc()).limit(5))
    ).scalars().all()
    recent_logs = (
        await db.execute(select(AdminActivityLog).order_by(AdminActivityLog.created_at.desc()).limit(10))
    ).scalars().all()

    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_projects": total_projects,
        "published_projects": published_projects,
        "archived_projects": archived_projects,
        "total_pages": total_pages,
        "total_analyses": total_analyses,
        "total_ai_requests": total_ai_requests,
        "failed_ai_requests": failed_ai_requests,
        "open_support_tickets": open_support_tickets,
        "avg_seo_score": round(float(avg_seo), 2) if avg_seo is not None else 0.0,
        "avg_geo_score": round(float(avg_geo), 2) if avg_geo is not None else 0.0,
        "avg_quality_score": round(float(avg_quality), 2) if avg_quality is not None else 0.0,
        "timeseries_14d": [buckets[d] for d in days],
        "recent_registrations": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u in recent_users
        ],
        "recent_activity": [
            AdminActivityLogResponse.model_validate(log).model_dump(mode="json")
            for log in recent_logs
        ],
    }


# --- User Management ---

@router.get("/users")
async def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Paginated list of users with search, role, and active filters."""
    filters = []
    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(User.email.ilike(term), User.full_name.ilike(term)))
    if role:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active == is_active)

    count_stmt = select(func.count(User.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    stmt = select(User).order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit)
    if filters:
        stmt = stmt.where(*filters)
    users = (await db.execute(stmt)).scalars().all()

    items: list[AdminUserItem] = []
    for u in users:
        pcount = int(
            (
                await db.execute(select(func.count(Project.id)).where(Project.owner_id == u.id))
            ).scalar_one()
            or 0
        )
        items.append(
            AdminUserItem(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=getattr(u, "role", "USER"),
                is_active=u.is_active,
                failed_login_attempts=getattr(u, "failed_login_attempts", 0) or 0,
                locked_until=getattr(u, "locked_until", None),
                last_login_at=getattr(u, "last_login_at", None),
                created_at=u.created_at,
                projects_count=pcount,
            )
        )

    pages_total = max(1, math.ceil(total / limit))
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "per_page": limit,
        "pages": pages_total,
    }


@router.get("/users/{user_id}", response_model=AdminUserDetail)
async def get_user_detail(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Get detailed profile, projects, and analysis reports for a single user."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    projects = (
        await db.execute(
            select(Project).where(Project.owner_id == user.id).order_by(Project.created_at.desc())
        )
    ).scalars().all()
    project_ids = [p.id for p in projects]

    reports = []
    if project_ids:
        reports = (
            await db.execute(
                select(AnalysisReport)
                .where(AnalysisReport.project_id.in_(project_ids))
                .order_by(AnalysisReport.created_at.desc())
                .limit(20)
            )
        ).scalars().all()

    return AdminUserDetail(
        user=AdminUserItem(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=getattr(user, "role", "USER"),
            is_active=user.is_active,
            failed_login_attempts=getattr(user, "failed_login_attempts", 0) or 0,
            locked_until=getattr(user, "locked_until", None),
            last_login_at=getattr(user, "last_login_at", None),
            created_at=user.created_at,
            projects_count=len(projects),
        ),
        projects=[
            {
                "id": str(p.id),
                "name": p.name,
                "status": p.status.value if p.status else "draft",
                "is_archived": getattr(p, "is_archived", False),
                "created_at": p.created_at.isoformat(),
            }
            for p in projects
        ],
        analysis_reports=[
            {
                "id": str(r.id),
                "project_id": str(r.project_id),
                "report_type": r.report_type.value if r.report_type else "quality",
                "seo_score": r.seo_score,
                "geo_score": r.geo_score,
                "quality_score": r.quality_score,
                "total_issues": r.total_issues,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
    )


@router.patch("/users/{user_id}", response_model=AdminUserItem)
async def update_user_by_admin(
    user_id: uuid.UUID,
    body: AdminUserUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Update a user's active status, role, or name, blocking self-lockout and last-admin removal."""
    ip = _client_ip(request)
    target = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Self-protection checks
    if target.id == admin.id:
        if body.is_active is False:
            _log_admin_action(
                db, admin, "user_update", "user", str(target.id),
                {"reason": "self_deactivation_blocked"}, "failure", ip,
            )
            await db.flush()
            await _commit_safely(db)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate your own admin account.",
            )
        if body.role is not None and body.role != UserRole.ADMIN.value:
            _log_admin_action(
                db, admin, "user_update", "user", str(target.id),
                {"reason": "self_demotion_blocked"}, "failure", ip,
            )
            await db.flush()
            await _commit_safely(db)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote your own admin role.",
            )

    # Last-admin protection
    is_target_active_admin = (
        getattr(target, "role", "USER") == UserRole.ADMIN.value and target.is_active
    )
    removes_admin_privilege = (
        (body.role is not None and body.role != UserRole.ADMIN.value)
        or (body.is_active is False)
    )
    if is_target_active_admin and removes_admin_privilege:
        active_admin_count = await _count_active_admins(db)
        if active_admin_count <= 1:
            _log_admin_action(
                db, admin, "user_update", "user", str(target.id),
                {"reason": "last_admin_protected"}, "failure", ip,
            )
            await db.flush()
            await _commit_safely(db)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot modify or deactivate the last remaining ADMIN account.",
            )

    changes: dict[str, Any] = {}
    if body.is_active is not None and body.is_active != target.is_active:
        changes["is_active"] = {"old": target.is_active, "new": body.is_active}
        target.is_active = body.is_active
    if body.role is not None and body.role != target.role:
        changes["role"] = {"old": target.role, "new": body.role}
        target.role = body.role
    if body.full_name is not None and body.full_name.strip():
        changes["full_name"] = {"old": target.full_name, "new": body.full_name.strip()}
        target.full_name = body.full_name.strip()

    _log_admin_action(db, admin, "user_update", "user", str(target.id), changes, "success", ip)
    await db.flush()
    await db.refresh(target)

    pcount = int(
        (await db.execute(select(func.count(Project.id)).where(Project.owner_id == target.id))).scalar_one()
        or 0
    )
    return AdminUserItem(
        id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=target.role,
        is_active=target.is_active,
        failed_login_attempts=getattr(target, "failed_login_attempts", 0) or 0,
        locked_until=getattr(target, "locked_until", None),
        last_login_at=getattr(target, "last_login_at", None),
        created_at=target.created_at,
        projects_count=pcount,
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_by_admin(
    user_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Delete a user account, blocking self-deletion and deleting the last remaining ADMIN."""
    ip = _client_ip(request)
    target = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.id == admin.id:
        _log_admin_action(
            db, admin, "user_delete", "user", str(target.id),
            {"reason": "self_delete_blocked"}, "failure", ip,
        )
        await db.flush()
        await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own admin account.",
        )

    if getattr(target, "role", "USER") == UserRole.ADMIN.value and target.is_active:
        active_admin_count = await _count_active_admins(db)
        if active_admin_count <= 1:
            _log_admin_action(
                db, admin, "user_delete", "user", str(target.id),
                {"reason": "last_admin_protected"}, "failure", ip,
            )
            await db.flush()
            await _commit_safely(db)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete the last remaining ADMIN account.",
            )

    _log_admin_action(
        db, admin, "user_delete", "user", str(target.id), {"email": target.email}, "success", ip
    )
    await db.delete(target)
    await db.flush()
    return None


# --- Website / Project Moderation ---

@router.get("/websites")
async def list_websites_admin(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    archived: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Paginated list of all projects/websites across the platform."""
    filters = []
    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(Project.name.ilike(term), Project.description.ilike(term)))
    if status_filter:
        try:
            filters.append(Project.status == ProjectStatus(status_filter))
        except ValueError:
            pass
    if archived is not None:
        filters.append(Project.is_archived == archived)

    count_stmt = select(func.count(Project.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    stmt = select(Project).order_by(Project.updated_at.desc()).offset((page - 1) * limit).limit(limit)
    if filters:
        stmt = stmt.where(*filters)
    projects = (await db.execute(stmt)).scalars().all()

    items: list[AdminWebsiteItem] = []
    for p in projects:
        owner = (await db.execute(select(User).where(User.id == p.owner_id))).scalar_one_or_none()
        pages_count = int(
            (await db.execute(select(func.count(Page.id)).where(Page.project_id == p.id))).scalar_one()
            or 0
        )
        latest_rep = (
            await db.execute(
                select(AnalysisReport)
                .where(AnalysisReport.project_id == p.id)
                .order_by(AnalysisReport.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        items.append(
            AdminWebsiteItem(
                id=p.id,
                owner_id=p.owner_id,
                owner_email=owner.email if owner else None,
                name=p.name,
                description=p.description,
                status=p.status.value if p.status else "draft",
                is_archived=getattr(p, "is_archived", False),
                pages_count=pages_count,
                seo_score=latest_rep.seo_score if latest_rep else None,
                geo_score=latest_rep.geo_score if latest_rep else None,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )

    pages_total = max(1, math.ceil(total / limit))
    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "per_page": limit,
        "pages": pages_total,
    }


@router.get("/websites/{project_id}", response_model=AdminWebsiteDetail)
async def get_website_detail_admin(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Get detailed website metadata, owner, pages, and version count."""
    p = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    owner = (await db.execute(select(User).where(User.id == p.owner_id))).scalar_one_or_none()
    pages = (
        await db.execute(select(Page).where(Page.project_id == p.id).order_by(Page.slug.asc()))
    ).scalars().all()
    page_ids = [pg.id for pg in pages]
    versions_count = 0
    if page_ids:
        versions_count = int(
            (
                await db.execute(
                    select(func.count(PageVersion.id)).where(PageVersion.page_id.in_(page_ids))
                )
            ).scalar_one()
            or 0
        )

    latest_rep = (
        await db.execute(
            select(AnalysisReport)
            .where(AnalysisReport.project_id == p.id)
            .order_by(AnalysisReport.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    return AdminWebsiteDetail(
        website=AdminWebsiteItem(
            id=p.id,
            owner_id=p.owner_id,
            owner_email=owner.email if owner else None,
            name=p.name,
            description=p.description,
            status=p.status.value if p.status else "draft",
            is_archived=getattr(p, "is_archived", False),
            pages_count=len(pages),
            seo_score=latest_rep.seo_score if latest_rep else None,
            geo_score=latest_rep.geo_score if latest_rep else None,
            created_at=p.created_at,
            updated_at=p.updated_at,
        ),
        pages=[
            {
                "id": str(pg.id),
                "slug": pg.slug,
                "title": pg.title,
                "meta_title": pg.meta_title,
                "version_number": pg.version_number,
                "updated_at": pg.updated_at.isoformat(),
            }
            for pg in pages
        ],
        versions_count=versions_count,
    )


@router.patch("/websites/{project_id}", response_model=AdminWebsiteItem)
async def update_website_admin(
    project_id: uuid.UUID,
    body: AdminWebsiteUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Archive/unarchive or update status of a website."""
    ip = _client_ip(request)
    p = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    changes: dict[str, Any] = {}
    if body.is_archived is not None:
        changes["is_archived"] = {"old": getattr(p, "is_archived", False), "new": body.is_archived}
        p.is_archived = body.is_archived
    if body.status is not None:
        try:
            new_status = ProjectStatus(body.status)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid project status")
        changes["status"] = {"old": p.status.value if p.status else "draft", "new": new_status.value}
        p.status = new_status

    _log_admin_action(db, admin, "website_update", "project", str(p.id), changes, "success", ip)
    await db.flush()
    await db.refresh(p)

    owner = (await db.execute(select(User).where(User.id == p.owner_id))).scalar_one_or_none()
    pages_count = int(
        (await db.execute(select(func.count(Page.id)).where(Page.project_id == p.id))).scalar_one() or 0
    )
    return AdminWebsiteItem(
        id=p.id,
        owner_id=p.owner_id,
        owner_email=owner.email if owner else None,
        name=p.name,
        description=p.description,
        status=p.status.value if p.status else "draft",
        is_archived=getattr(p, "is_archived", False),
        pages_count=pages_count,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


@router.delete("/websites/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_website_admin(
    project_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Delete a website/project from the platform."""
    ip = _client_ip(request)
    p = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    _log_admin_action(
        db, admin, "website_delete", "project", str(p.id), {"name": p.name}, "success", ip
    )
    await db.delete(p)
    await db.flush()
    return None


# --- AI & SEO/GEO Monitoring ---

@router.get("/ai-monitoring")
async def get_ai_monitoring(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Return real AI telemetry counts, latency, token totals, operation breakdown, and error logs."""
    logs = (
        await db.execute(select(ApiTelemetryLog).order_by(ApiTelemetryLog.created_at.desc()))
    ).scalars().all()
    sys_setting = await _get_or_create_settings(db)

    total = len(logs)
    success_count = sum(1 for l in logs if l.status == "success")
    failed_count = sum(1 for l in logs if l.status == "failed")
    error_rate_pct = round((failed_count / total) * 100.0, 2) if total > 0 else 0.0
    avg_ms = round(sum(l.response_time_ms for l in logs) / total, 2) if total > 0 else 0.0
    prompt_tokens = sum(l.prompt_tokens or 0 for l in logs)
    completion_tokens = sum(l.completion_tokens or 0 for l in logs)

    by_op_map: dict[str, dict[str, Any]] = {}
    for l in logs:
        bucket = by_op_map.setdefault(
            l.operation,
            {"operation": l.operation, "total": 0, "success": 0, "failed": 0, "latency_sum": 0},
        )
        bucket["total"] += 1
        bucket["success"] += 1 if l.status == "success" else 0
        bucket["failed"] += 1 if l.status == "failed" else 0
        bucket["latency_sum"] += l.response_time_ms

    by_operation = [
        {
            "operation": b["operation"],
            "total": b["total"],
            "success": b["success"],
            "failed": b["failed"],
            "avg_response_time_ms": round(b["latency_sum"] / b["total"], 2) if b["total"] else 0.0,
        }
        for b in by_op_map.values()
    ]

    recent_errors = [
        {
            "id": str(l.id),
            "operation": l.operation,
            "model": l.model,
            "response_time_ms": l.response_time_ms,
            "error_message": l.error_message,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
        if l.status == "failed"
    ][:20]

    return {
        "total_requests": total,
        "success_count": success_count,
        "failed_count": failed_count,
        "error_rate_pct": error_rate_pct,
        "avg_response_time_ms": avg_ms,
        "total_prompt_tokens": prompt_tokens,
        "total_completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "by_operation": by_operation,
        "recent_errors": recent_errors,
        "limits": {
            "ai_model": sys_setting.ai_model,
            "api_rate_limit_per_hour": sys_setting.api_rate_limit_per_hour,
            "ai_alert_threshold_pct": sys_setting.ai_alert_threshold_pct,
            "alert_triggered": error_rate_pct >= sys_setting.ai_alert_threshold_pct and total > 0,
        },
    }


@router.get("/seo-geo-monitoring")
async def get_seo_geo_monitoring(
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    user_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Aggregate SEO and GEO analysis telemetry, averages, and top failing rules."""
    filters = []
    if date_from:
        filters.append(AnalysisReport.created_at >= date_from)
    if date_to:
        filters.append(AnalysisReport.created_at <= date_to)
    if user_id:
        user_project_ids = (
            await db.execute(select(Project.id).where(Project.owner_id == user_id))
        ).scalars().all()
        if not user_project_ids:
            return {
                "total_analyses": 0,
                "seo_analyses": 0,
                "geo_analyses": 0,
                "quality_analyses": 0,
                "avg_seo_score": 0.0,
                "avg_geo_score": 0.0,
                "avg_quality_score": 0.0,
                "top_failing_seo_rules": [],
                "top_failing_geo_rules": [],
                "error_count": 0,
                "recent_analyses": [],
            }
        filters.append(AnalysisReport.project_id.in_(user_project_ids))

    stmt = select(AnalysisReport).order_by(AnalysisReport.created_at.desc())
    if filters:
        stmt = stmt.where(*filters)
    reports = (await db.execute(stmt)).scalars().all()

    seo_vals = [r.seo_score for r in reports if r.seo_score is not None]
    geo_vals = [r.geo_score for r in reports if r.geo_score is not None]
    qual_vals = [r.quality_score for r in reports if r.quality_score is not None]

    report_ids = [r.id for r in reports]
    seo_rule_counts: dict[str, int] = {}
    geo_rule_counts: dict[str, int] = {}
    if report_ids:
        issues = (
            await db.execute(select(Issue).where(Issue.report_id.in_(report_ids)))
        ).scalars().all()
        for iss in issues:
            if iss.rule_id in SEO_RULE_IDS:
                seo_rule_counts[iss.rule_id] = seo_rule_counts.get(iss.rule_id, 0) + 1
            elif iss.rule_id in GEO_RULE_IDS:
                geo_rule_counts[iss.rule_id] = geo_rule_counts.get(iss.rule_id, 0) + 1

    geo_error_count = int(
        (
            await db.execute(
                select(func.count(ApiTelemetryLog.id)).where(
                    ApiTelemetryLog.operation == "geo_analysis",
                    ApiTelemetryLog.status == "failed",
                )
            )
        ).scalar_one()
        or 0
    )

    return {
        "total_analyses": len(reports),
        "seo_analyses": sum(1 for r in reports if r.report_type == ReportType.seo),
        "geo_analyses": sum(1 for r in reports if r.report_type == ReportType.geo),
        "quality_analyses": sum(1 for r in reports if r.report_type == ReportType.quality),
        "avg_seo_score": round(sum(seo_vals) / len(seo_vals), 2) if seo_vals else 0.0,
        "avg_geo_score": round(sum(geo_vals) / len(geo_vals), 2) if geo_vals else 0.0,
        "avg_quality_score": round(sum(qual_vals) / len(qual_vals), 2) if qual_vals else 0.0,
        "top_failing_seo_rules": [
            {"rule_id": k, "count": v}
            for k, v in sorted(seo_rule_counts.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "top_failing_geo_rules": [
            {"rule_id": k, "count": v}
            for k, v in sorted(geo_rule_counts.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "error_count": geo_error_count,
        "recent_analyses": [
            {
                "id": str(r.id),
                "project_id": str(r.project_id),
                "report_type": r.report_type.value if r.report_type else "quality",
                "seo_score": r.seo_score,
                "geo_score": r.geo_score,
                "quality_score": r.quality_score,
                "total_issues": r.total_issues,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports[:20]
        ],
    }


# --- Theme Management ---

@router.get("/themes", response_model=list[ThemeResponse])
async def list_themes_admin(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """List all platform themes."""
    return (await db.execute(select(Theme).order_by(Theme.is_default.desc(), Theme.name.asc()))).scalars().all()


@router.post("/themes", response_model=ThemeResponse, status_code=status.HTTP_201_CREATED)
async def create_theme_admin(
    body: ThemeCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Create a new custom platform theme."""
    existing = (await db.execute(select(Theme).where(Theme.name == body.name))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Theme name already exists")

    if body.is_default:
        others = (await db.execute(select(Theme).where(Theme.is_default.is_(True)))).scalars().all()
        for t in others:
            t.is_default = False

    theme = Theme(
        name=body.name,
        description=body.description,
        palette=body.palette,
        fonts=body.fonts,
        is_default=body.is_default,
        is_system=False,
        created_by=admin.id,
    )
    db.add(theme)
    await db.flush()
    await db.refresh(theme)

    if body.is_default:
        sys_setting = await _get_or_create_settings(db)
        sys_setting.default_theme_id = theme.id
        sys_setting.updated_by = admin.id

    _log_admin_action(
        db, admin, "theme_create", "theme", str(theme.id), {"name": theme.name}, "success", _client_ip(request)
    )
    await db.flush()
    return theme


@router.put("/themes/{theme_id}", response_model=ThemeResponse)
async def update_theme_admin(
    theme_id: uuid.UUID,
    body: ThemeUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Update a theme's name, description, palette, or fonts."""
    theme = (await db.execute(select(Theme).where(Theme.id == theme_id))).scalar_one_or_none()
    if not theme:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")

    if body.name is not None and body.name != theme.name:
        dup = (
            await db.execute(select(Theme).where(Theme.name == body.name, Theme.id != theme_id))
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Theme name already exists")
        theme.name = body.name
    if body.description is not None:
        theme.description = body.description
    if body.palette is not None:
        theme.palette = body.palette
    if body.fonts is not None:
        theme.fonts = body.fonts

    _log_admin_action(
        db, admin, "theme_update", "theme", str(theme.id), {"name": theme.name}, "success", _client_ip(request)
    )
    await db.flush()
    await db.refresh(theme)
    return theme


@router.delete("/themes/{theme_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_theme_admin(
    theme_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Delete a custom theme (system or default themes cannot be deleted)."""
    theme = (await db.execute(select(Theme).where(Theme.id == theme_id))).scalar_one_or_none()
    if not theme:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")

    if theme.is_system or theme.is_default:
        _log_admin_action(
            db, admin, "theme_delete", "theme", str(theme.id),
            {"reason": "system_or_default_protected"}, "failure", _client_ip(request),
        )
        await db.flush()
        await _commit_safely(db)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete a system or active default theme.",
        )

    _log_admin_action(
        db, admin, "theme_delete", "theme", str(theme.id), {"name": theme.name}, "success", _client_ip(request)
    )
    await db.delete(theme)
    await db.flush()
    return None


@router.post("/themes/{theme_id}/default", response_model=ThemeResponse)
async def set_default_theme_admin(
    theme_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Set platform default theme (never overwrites individual User.preferences)."""
    theme = (await db.execute(select(Theme).where(Theme.id == theme_id))).scalar_one_or_none()
    if not theme:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")

    all_themes = (await db.execute(select(Theme))).scalars().all()
    for t in all_themes:
        t.is_default = t.id == theme.id

    sys_setting = await _get_or_create_settings(db)
    sys_setting.default_theme_id = theme.id
    sys_setting.updated_by = admin.id

    _log_admin_action(
        db, admin, "theme_set_default", "theme", str(theme.id), {"name": theme.name}, "success", _client_ip(request)
    )
    await db.flush()
    await db.refresh(theme)
    return theme


# --- System Settings & Health ---

@router.get("/settings", response_model=SystemSettingsResponse)
async def get_system_settings_admin(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Return global non-secret system settings."""
    return await _get_or_create_settings(db)


@router.put("/settings", response_model=SystemSettingsResponse)
async def update_system_settings_admin(
    body: SystemSettingsUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Update validated global platform settings."""
    sys_setting = await _get_or_create_settings(db)
    changes: dict[str, Any] = {}

    for field in (
        "app_name",
        "maintenance_mode",
        "registration_enabled",
        "ai_model",
        "api_rate_limit_per_hour",
        "max_projects_per_user",
        "max_upload_mb",
        "default_theme_id",
        "default_typography",
        "ai_alert_threshold_pct",
        "daily_generation_limit",
        "daily_edit_limit",
        "agent_configs",
    ):
        val = getattr(body, field)
        if val is not None:
            old = getattr(sys_setting, field)
            changes[field] = {
                "old": str(old) if isinstance(old, uuid.UUID) else old,
                "new": str(val) if isinstance(val, uuid.UUID) else val,
            }
            setattr(sys_setting, field, val)

    sys_setting.updated_by = admin.id
    _log_admin_action(
        db, admin, "settings_update", "system_settings", "1", changes, "success", _client_ip(request)
    )
    await db.flush()
    await db.refresh(sys_setting)
    return sys_setting


@router.get("/system-health")
async def get_system_health_admin(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Execute live DB check (SELECT 1) and return sanitized health diagnostics."""
    db_connected = False
    db_latency_ms = None
    t0 = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        db_connected = True
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception:
        db_connected = False

    sys_setting = await _get_or_create_settings(db)
    gemini_configured = bool(
        settings.GEMINI_API_KEY and "your-gemini-api-key" not in settings.GEMINI_API_KEY
    )

    return {
        "status": "healthy" if db_connected else "degraded",
        "db_connected": db_connected,
        "db_latency_ms": db_latency_ms,
        "gemini_key_configured": gemini_configured,
        "debug_mode": settings.DEBUG,
        "app_version": settings.APP_VERSION,
        "maintenance_mode": sys_setting.maintenance_mode,
        "registration_enabled": sys_setting.registration_enabled,
    }


# --- Audit Logs & Support Tickets ---

@router.get("/audit-logs")
async def list_admin_audit_logs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    action: Optional[str] = Query(None),
    log_status: Optional[str] = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Paginated list of admin activity audit logs."""
    filters = []
    if action:
        filters.append(AdminActivityLog.action.ilike(f"%{action.strip()}%"))
    if log_status:
        filters.append(AdminActivityLog.status == log_status)

    count_stmt = select(func.count(AdminActivityLog.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    stmt = (
        select(AdminActivityLog)
        .order_by(AdminActivityLog.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    if filters:
        stmt = stmt.where(*filters)
    rows = (await db.execute(stmt)).scalars().all()

    return {
        "items": [AdminActivityLogResponse.model_validate(r) for r in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "per_page": limit,
        "pages": max(1, math.ceil(total / limit)),
    }


@router.get("/support")
async def list_support_tickets_admin(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    ticket_status: Optional[str] = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Paginated list of user support tickets for admin triage."""
    filters = []
    if search:
        term = f"%{search.strip()}%"
        filters.append(or_(SupportTicket.subject.ilike(term), SupportTicket.message.ilike(term)))
    if ticket_status:
        filters.append(SupportTicket.status == ticket_status)

    count_stmt = select(func.count(SupportTicket.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    stmt = (
        select(SupportTicket)
        .order_by(SupportTicket.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    if filters:
        stmt = stmt.where(*filters)
    tickets = (await db.execute(stmt)).scalars().all()

    items: list[SupportTicketResponse] = []
    for t in tickets:
        u = (await db.execute(select(User).where(User.id == t.user_id))).scalar_one_or_none()
        items.append(
            SupportTicketResponse(
                id=t.id,
                user_id=t.user_id,
                user_email=u.email if u else None,
                subject=t.subject,
                message=t.message,
                category=t.category,
                priority=t.priority,
                status=t.status,
                admin_notes=t.admin_notes,
                assigned_admin_id=t.assigned_admin_id,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "per_page": limit,
        "pages": max(1, math.ceil(total / limit)),
    }


@router.patch("/support/{ticket_id}", response_model=SupportTicketResponse)
async def update_support_ticket_admin(
    ticket_id: uuid.UUID,
    body: SupportTicketUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Update ticket status, priority, admin notes, or assigned admin."""
    ticket = (
        await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))
    ).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found")

    changes: dict[str, Any] = {}
    if body.status is not None:
        changes["status"] = {"old": ticket.status, "new": body.status}
        ticket.status = body.status
    if body.priority is not None:
        changes["priority"] = {"old": ticket.priority, "new": body.priority}
        ticket.priority = body.priority
    if body.admin_notes is not None:
        ticket.admin_notes = body.admin_notes
        changes["admin_notes_updated"] = True
    if body.assigned_admin_id is not None:
        ticket.assigned_admin_id = body.assigned_admin_id
        changes["assigned_admin_id"] = str(body.assigned_admin_id)

    _log_admin_action(
        db, admin, "support_ticket_update", "support_ticket", str(ticket.id), changes, "success", _client_ip(request)
    )
    await db.flush()
    await db.refresh(ticket)

    u = (await db.execute(select(User).where(User.id == ticket.user_id))).scalar_one_or_none()
    return SupportTicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        user_email=u.email if u else None,
        subject=ticket.subject,
        message=ticket.message,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        admin_notes=ticket.admin_notes,
        assigned_admin_id=ticket.assigned_admin_id,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


# --- Agentic AI Monitoring, Configuration & Evaluation ---

@router.get("/agents")
async def get_admin_agents_overview(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Return agent execution metrics, failure logs, daily usage stats, and agent configs."""
    sys_setting = await _get_or_create_settings(db)
    agent_configs = sys_setting.agent_configs or {
        "planner": True,
        "builder": True,
        "editor": True,
        "seo_geo": True,
        "tester": True,
    }

    total_executions = (await db.execute(select(func.count(AgentExecution.id)))).scalar() or 0
    failed_executions = (
        await db.execute(
            select(func.count(AgentExecution.id)).where(AgentExecution.status == "failed")
        )
    ).scalar() or 0

    step_rows = (
        await db.execute(
            select(
                AgentExecutionStep.agent_name,
                func.count(AgentExecutionStep.id),
                func.avg(AgentExecutionStep.duration_ms),
            ).group_by(AgentExecutionStep.agent_name)
        )
    ).all()
    per_agent_stats = [
        {
            "agent_name": row[0],
            "total_runs": int(row[1] or 0),
            "avg_duration_ms": round(float(row[2] or 0.0), 1),
        }
        for row in step_rows
    ]

    recent_execs = (
        await db.execute(
            select(AgentExecution).order_by(AgentExecution.created_at.desc()).limit(25)
        )
    ).scalars().all()

    total_gen_today = (
        await db.execute(select(func.coalesce(func.sum(DailyUsageRecord.generations_used), 0)))
    ).scalar() or 0
    total_edits_today = (
        await db.execute(select(func.coalesce(func.sum(DailyUsageRecord.edits_used), 0)))
    ).scalar() or 0

    evals = (
        await db.execute(
            select(AgentEvaluation).order_by(AgentEvaluation.created_at.desc()).limit(20)
        )
    ).scalars().all()

    return {
        "agent_configs": agent_configs,
        "daily_generation_limit": sys_setting.daily_generation_limit,
        "daily_edit_limit": sys_setting.daily_edit_limit,
        "total_executions": total_executions,
        "failed_executions": failed_executions,
        "total_generations_recorded": int(total_gen_today),
        "total_edits_recorded": int(total_edits_today),
        "per_agent_stats": per_agent_stats,
        "recent_executions": [
            {
                "id": str(e.id),
                "project_id": str(e.project_id) if e.project_id else None,
                "user_id": str(e.user_id) if e.user_id else None,
                "workflow_type": e.workflow_type,
                "status": e.status,
                "current_agent": e.current_agent,
                "input_prompt": e.input_prompt,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_execs
        ],
        "evaluations": [
            {
                "id": str(ev.id),
                "category": ev.category,
                "success": ev.success,
                "code_valid": ev.code_valid,
                "responsive_ok": ev.responsive_ok,
                "seo_score": ev.seo_score,
                "geo_score": ev.geo_score,
                "test_passed": ev.test_passed,
                "edit_accuracy_score": ev.edit_accuracy_score,
                "duration_ms": ev.duration_ms,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in evals
        ],
    }


@router.patch("/agents/config")
async def update_agent_configs_admin(
    body: dict[str, bool],
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Enable or disable individual AI agents."""
    sys_setting = await _get_or_create_settings(db)
    allowed = {"planner", "builder", "editor", "seo_geo", "tester"}
    current = dict(sys_setting.agent_configs or {k: True for k in allowed})
    for k, v in body.items():
        if k in allowed:
            current[k] = bool(v)
    sys_setting.agent_configs = current
    sys_setting.updated_by = admin.id
    _log_admin_action(
        db, admin, "agent_config_update", "system_settings", "1", current, "success", _client_ip(request)
    )
    await db.flush()
    return {"agent_configs": current}


@router.post("/evaluations/run")
async def run_agent_evaluation_suite_admin(
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Run automated multi-category agent evaluation suite and persist metrics."""
    results = await EvaluationService().run_suite(db)
    _log_admin_action(
        db, admin, "agent_evaluation_run", "agent_evaluations", None, {"cases": len(results)}, "success", _client_ip(request)
    )
    return {"cases_evaluated": len(results), "results": results}


class ProviderUpdatePayload(BaseModel):
    default_provider: Optional[str] = None
    fallback_provider: Optional[str] = None
    max_concurrent_generations: Optional[int] = None
    ollama_enabled: Optional[bool] = None
    ollama_model: Optional[str] = None
    ollama_timeout: Optional[int] = None
    gemini_enabled: Optional[bool] = None
    gemini_model: Optional[str] = None
    task_routing: Optional[dict[str, str]] = None


@router.get("/ai-providers")
async def get_ai_providers_admin(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Return AI provider health, installed Ollama models, routing config, queue status, and usage stats."""
    from app.services.ai_service import merge_provider_configs
    from app.services.job_store import job_store
    from app.services.ollama_provider import OllamaProvider

    sys_setting = await _get_or_create_settings(db)
    config = merge_provider_configs(sys_setting.provider_configs)

    ollama_model = str(config["providers"]["ollama"].get("model") or settings.OLLAMA_MODEL)
    ollama = OllamaProvider(default_model=ollama_model)
    ollama_health = await ollama.check_health(model_name=ollama_model)

    gemini_configured = bool(
        settings.GEMINI_API_KEY and "your-gemini-api-key" not in settings.GEMINI_API_KEY
    )

    logs = (await db.execute(select(ApiTelemetryLog))).scalars().all()
    by_provider: dict[str, dict[str, Any]] = {}
    for row in logs:
        pname = getattr(row, "provider", None) or "gemini"
        bucket = by_provider.setdefault(
            pname,
            {"provider": pname, "total": 0, "success": 0, "failed": 0, "latency_sum": 0},
        )
        bucket["total"] += 1
        bucket["success"] += 1 if row.status == "success" else 0
        bucket["failed"] += 1 if row.status == "failed" else 0
        bucket["latency_sum"] += row.response_time_ms

    provider_stats = [
        {
            "provider": b["provider"],
            "total": b["total"],
            "success": b["success"],
            "failed": b["failed"],
            "avg_response_time_ms": round(b["latency_sum"] / b["total"], 2) if b["total"] else 0.0,
        }
        for b in by_provider.values()
    ]

    return {
        "config": config,
        "ollama": {
            **ollama_health,
            "api_key_configured": bool(settings.OLLAMA_API_KEY),
        },
        "gemini": {
            "configured": gemini_configured,
            "model": config["providers"]["gemini"].get("model") or settings.GEMINI_MODEL,
            "enabled": bool(config["providers"]["gemini"].get("enabled", gemini_configured)),
        },
        "queue": job_store.get_queue_summary(),
        "provider_stats": provider_stats,
    }


@router.put("/ai-providers")
async def update_ai_providers_admin(
    payload: ProviderUpdatePayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Update active AI provider, Ollama model, task routing, and concurrency limits (Admin only)."""
    from app.services.ai_service import DEFAULT_TASK_ROUTING, merge_provider_configs

    sys_setting = await _get_or_create_settings(db)
    current = merge_provider_configs(sys_setting.provider_configs)

    if payload.default_provider is not None:
        if payload.default_provider not in ("ollama", "gemini"):
            raise HTTPException(status_code=400, detail="default_provider must be 'ollama' or 'gemini'.")
        current["default_provider"] = payload.default_provider

    if payload.fallback_provider is not None:
        if payload.fallback_provider not in ("ollama", "gemini", "none"):
            raise HTTPException(status_code=400, detail="fallback_provider must be 'ollama', 'gemini', or 'none'.")
        current["fallback_provider"] = payload.fallback_provider

    if payload.max_concurrent_generations is not None:
        if payload.max_concurrent_generations < 1 or payload.max_concurrent_generations > 20:
            raise HTTPException(status_code=400, detail="max_concurrent_generations must be between 1 and 20.")
        current["max_concurrent_generations"] = payload.max_concurrent_generations

    if payload.ollama_enabled is not None:
        current["providers"]["ollama"]["enabled"] = bool(payload.ollama_enabled)
    if payload.ollama_model is not None:
        clean_model = payload.ollama_model.strip()
        if not clean_model or len(clean_model) > 120:
            raise HTTPException(status_code=400, detail="Invalid Ollama model name.")
        current["providers"]["ollama"]["model"] = clean_model
    if payload.ollama_timeout is not None:
        if payload.ollama_timeout < 10 or payload.ollama_timeout > 600:
            raise HTTPException(status_code=400, detail="ollama_timeout must be between 10 and 600 seconds.")
        current["providers"]["ollama"]["timeout_seconds"] = payload.ollama_timeout

    if payload.gemini_enabled is not None:
        current["providers"]["gemini"]["enabled"] = bool(payload.gemini_enabled)
    if payload.gemini_model is not None:
        clean_g = payload.gemini_model.strip()
        if not clean_g or len(clean_g) > 120:
            raise HTTPException(status_code=400, detail="Invalid Gemini model name.")
        current["providers"]["gemini"]["model"] = clean_g

    if payload.task_routing is not None:
        for task_name, provider_name in payload.task_routing.items():
            if task_name not in DEFAULT_TASK_ROUTING:
                raise HTTPException(status_code=400, detail=f"Unknown routing task: {task_name}")
            if provider_name not in ("ollama", "gemini"):
                raise HTTPException(status_code=400, detail=f"Invalid provider for {task_name}: {provider_name}")
            current["task_routing"][task_name] = provider_name

    sys_setting.provider_configs = current
    sys_setting.updated_by = admin.id
    _log_admin_action(
        db,
        admin,
        "ai_provider_config_update",
        "system_settings",
        "1",
        {
            "default_provider": current["default_provider"],
            "fallback_provider": current["fallback_provider"],
            "ollama_model": current["providers"]["ollama"]["model"],
            "max_concurrent_generations": current["max_concurrent_generations"],
        },
        "success",
        _client_ip(request),
    )
    await db.commit()
    return {"config": current}


@router.post("/ai-providers/test")
async def test_ai_providers_admin(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Run live connectivity & model availability checks for configured AI providers."""
    from app.services.ai_service import merge_provider_configs
    from app.services.ollama_provider import OllamaProvider

    sys_setting = await _get_or_create_settings(db)
    config = merge_provider_configs(sys_setting.provider_configs)
    ollama_model = str(config["providers"]["ollama"].get("model") or settings.OLLAMA_MODEL)
    ollama_health = await OllamaProvider(default_model=ollama_model).check_health(model_name=ollama_model)
    gemini_configured = bool(
        settings.GEMINI_API_KEY and "your-gemini-api-key" not in settings.GEMINI_API_KEY
    )
    return {
        "ollama": ollama_health,
        "gemini": {
            "configured": gemini_configured,
            "model": config["providers"]["gemini"].get("model") or settings.GEMINI_MODEL,
        },
    }
