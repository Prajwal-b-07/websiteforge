import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db, AsyncSessionLocal
from app.models.project import Project
from app.models.brief import BusinessBrief
from app.models.user import User
from app.schemas.content import SitemapResponse
from app.schemas.brief import BusinessBriefSchema
from app.services.content_planner import ContentPlannerService
from app.services.job_store import job_store
from app.utils.security import get_current_user

router = APIRouter()


async def _plan_job_task(job_id: str, project_id: uuid.UUID):
    job_store.update_job(job_id, "running", "Generating content plan...")
    async with AsyncSessionLocal() as db:
        try:
            brief_result = await db.execute(
                select(BusinessBrief).where(BusinessBrief.project_id == project_id)
            )
            brief = brief_result.scalar_one_or_none()
            if not brief:
                job_store.update_job(job_id, "failed", error="Business brief not found.")
                return

            brief_schema = BusinessBriefSchema(
                business_name=brief.business_name or "",
                niche=brief.niche or "",
                target_audience=brief.target_audience or "",
                location=brief.location or "",
                services=brief.services or [],
                brand_tone=brief.brand_tone or "",
                goals=brief.goals or [],
            )
            planner = ContentPlannerService()
            sitemap = await planner.plan(brief_schema)
            structured = dict(brief.structured_data or {})
            structured["content_plan"] = sitemap.model_dump()
            brief.structured_data = structured
            await db.commit()
            job_store.update_job(
                job_id,
                "completed",
                "Content plan generated.",
                result=sitemap.model_dump(),
            )
        except Exception as exc:
            await db.rollback()
            job_store.update_job(job_id, "failed", error=str(exc))


@router.get("/{project_id}/content/plan")
async def get_content_plan(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve the previously generated content plan for a project."""
    proj = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if not proj.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    brief_res = await db.execute(select(BusinessBrief).where(BusinessBrief.project_id == project_id))
    brief = brief_res.scalar_one_or_none()
    if not brief or not brief.structured_data or "content_plan" not in brief.structured_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content plan not found")

    return brief.structured_data["content_plan"]


@router.post("/{project_id}/plan")
@router.post("/{project_id}/content/generate-plan")
async def generate_content_plan(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    async_job: bool = Query(default=False, description="Run planning as a background job"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Generate a content plan/sitemap for the project based on its business brief."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    brief_result = await db.execute(
        select(BusinessBrief).where(BusinessBrief.project_id == project_id)
    )
    brief = brief_result.scalar_one_or_none()
    if not brief:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Project has no business brief. Submit /brief first.",
        )

    if async_job:
        job = job_store.create_job(project_id, "plan")
        background_tasks.add_task(_plan_job_task, job["job_id"], project_id)
        return job

    brief_schema = BusinessBriefSchema(
        business_name=brief.business_name or "",
        niche=brief.niche or "",
        target_audience=brief.target_audience or "",
        location=brief.location or "",
        services=brief.services or [],
        brand_tone=brief.brand_tone or "",
        goals=brief.goals or [],
    )

    planner = ContentPlannerService()
    sitemap = await planner.plan(brief_schema)
    structured = dict(brief.structured_data or {})
    structured["content_plan"] = sitemap.model_dump()
    brief.structured_data = structured
    await db.flush()
    return sitemap
