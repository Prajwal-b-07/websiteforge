import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.project import Project
from app.models.user import User
from app.services.job_store import job_store
from app.services.usage_service import UsageLimitService
from app.utils.security import get_current_user

router = APIRouter()


@router.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get status of a background job by job_id."""
    job = await job_store.get_job_async(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    project_id = uuid.UUID(job["project_id"])
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    return job


@router.get("/projects/{project_id}/jobs/{job_id}")
async def get_project_job_status(
    project_id: uuid.UUID,
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get status of a background job scoped to a project."""
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    job = await job_store.get_job_async(job_id)
    if not job or job["project_id"] != str(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    return job


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel an active or queued generation job owned by the current user."""
    job = await job_store.get_job_async(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    project_id = uuid.UUID(job["project_id"])
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    prev_status = job.get("status")
    updated = await job_store.cancel_job_async(job_id)
    if prev_status in ("pending", "running") and job.get("job_type") == "generate":
        await UsageLimitService().release_generation_slot(db, current_user.id)
        await db.commit()
    return updated


@router.post("/projects/{project_id}/jobs/{job_id}/cancel")
async def cancel_project_job(
    project_id: uuid.UUID,
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel an active or queued project job owned by the current user."""
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    job = await job_store.get_job_async(job_id)
    if not job or job["project_id"] != str(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    prev_status = job.get("status")
    updated = await job_store.cancel_job_async(job_id)
    if prev_status in ("pending", "running") and job.get("job_type") == "generate":
        await UsageLimitService().release_generation_slot(db, current_user.id)
        await db.commit()
    return updated
