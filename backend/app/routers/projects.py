import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models.project import Project, ProjectStatus
from app.models.page import Page
from app.models.audit import AuditHistory
from app.models.admin import SystemSetting
from app.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    AuditHistoryResponse,
)
from app.utils.security import get_current_user

router = APIRouter()


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_in: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new project for the authenticated user, enforcing max_projects_per_user."""
    sys_res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    sys_setting = sys_res.scalar_one_or_none()
    if isinstance(sys_setting, SystemSetting) and sys_setting.max_projects_per_user > 0:
        count_res = await db.execute(
            select(func.count(Project.id)).where(Project.owner_id == current_user.id)
        )
        project_count = count_res.scalar_one() or 0
        if project_count >= sys_setting.max_projects_per_user:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Maximum project limit reached ({sys_setting.max_projects_per_user} projects per user).",
            )

    project = Project(
        owner_id=current_user.id,
        name=project_in.name,
        description=project_in.description,
        is_archived=False,
    )
    db.add(project)
    await db.flush()
    await db.refresh(project)
    return project


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all projects owned by the authenticated user."""
    result = await db.execute(
        select(Project).where(Project.owner_id == current_user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return ProjectListResponse(projects=list(projects), total=len(projects))


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a single project by ID."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: uuid.UUID,
    project_in: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a project's metadata or status."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if project_in.name is not None:
        project.name = project_in.name
    if project_in.description is not None:
        project.description = project_in.description
    if project_in.status is not None:
        project.status = project_in.status

    await db.flush()
    await db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a project owned by the authenticated user."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    await db.delete(project)
    await db.flush()
    return None


@router.get("/{project_id}/audit", response_model=list[AuditHistoryResponse])
async def get_project_audit_history(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return audit history entries for a project, ordered newest first."""
    proj_result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    audit_result = await db.execute(
        select(AuditHistory)
        .where(AuditHistory.project_id == project_id)
        .order_by(AuditHistory.created_at.desc())
    )
    return audit_result.scalars().all()


@router.post("/{project_id}/publish", response_model=ProjectResponse)
async def publish_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Explicitly publish a project once it has at least one generated page."""
    proj_result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = proj_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    pages_result = await db.execute(
        select(Page).where(Page.project_id == project_id)
    )
    pages = pages_result.scalars().all()
    if not pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot publish project without generated pages. Generate website first.",
        )

    old_status = project.status.value if project.status else ProjectStatus.draft.value
    project.status = ProjectStatus.published

    db.add(AuditHistory(
        project_id=project.id,
        user_id=current_user.id,
        action="project_published",
        entity_type="project",
        entity_id=str(project.id),
        old_value={"status": old_status},
        new_value={"status": ProjectStatus.published.value, "pages_count": len(pages)},
    ))

    await db.flush()
    await db.refresh(project)
    return project
