import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.project import Project
from app.models.brief import BusinessBrief
from app.models.user import User
from app.schemas.brief import BriefInput, BriefAnalysisResponse, BriefDBResponse
from app.services.brief_analyzer import BriefAnalyzerService
from app.utils.security import get_current_user

router = APIRouter()


async def _get_project_or_404(project_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession) -> Project:
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.get("/{project_id}/brief", response_model=BriefDBResponse)
async def get_brief(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch the saved business brief for a project."""
    await _get_project_or_404(project_id, current_user.id, db)
    result = await db.execute(
        select(BusinessBrief).where(BusinessBrief.project_id == project_id)
    )
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business brief not found")
    return brief


@router.post("/{project_id}/brief", response_model=BriefAnalysisResponse)
@router.post("/{project_id}/brief/analyze", response_model=BriefAnalysisResponse)
async def submit_brief(
    project_id: uuid.UUID,
    brief_input: BriefInput,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Analyze business brief (NLP or form) and save to DB."""
    await _get_project_or_404(project_id, current_user.id, db)

    analyzer = BriefAnalyzerService()
    result = await analyzer.analyze(brief_input)

    if result.status == "complete" and result.brief:
        existing = await db.execute(
            select(BusinessBrief).where(BusinessBrief.project_id == project_id)
        )
        brief_obj = existing.scalar_one_or_none()

        brief_data = result.brief.model_dump()
        if brief_obj:
            brief_obj.business_name = brief_data["business_name"]
            brief_obj.niche = brief_data["niche"]
            brief_obj.target_audience = brief_data["target_audience"]
            brief_obj.location = brief_data["location"]
            brief_obj.services = brief_data["services"]
            brief_obj.brand_tone = brief_data["brand_tone"]
            brief_obj.goals = brief_data["goals"]
            brief_obj.raw_input = brief_input.raw_input
            brief_obj.structured_data = brief_data
        else:
            brief_obj = BusinessBrief(
                project_id=project_id,
                business_name=brief_data["business_name"],
                niche=brief_data["niche"],
                target_audience=brief_data["target_audience"],
                location=brief_data["location"],
                services=brief_data["services"],
                brand_tone=brief_data["brand_tone"],
                goals=brief_data["goals"],
                raw_input=brief_input.raw_input,
                structured_data=brief_data,
            )
            db.add(brief_obj)

        await db.flush()

    return result
