import uuid
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, get_db
from app.models.brief import BusinessBrief
from app.models.project import Project
from app.models.user import User
from app.services.job_store import job_store
from app.services.usage_service import UsageLimitService
from app.utils.security import get_current_user

router = APIRouter()


class GenerateRequest(BaseModel):
    prompt: Optional[str] = None
    max_test_retries: int = 2


def _get_orchestrator_class():
    """Lazily load AgentOrchestrator so non-generation routes boot independently of LangGraph."""
    try:
        from app.agents.orchestrator import AgentOrchestrator
        return AgentOrchestrator
    except (ImportError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Website generation orchestrator is unavailable: {exc}",
        ) from exc


async def _run_orchestrated_generation(
    job_id: str,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    user_prompt: Optional[str],
    max_test_retries: int,
    resume_execution_id: Optional[uuid.UUID] = None,
) -> None:
    """Background task: run full LangGraph multi-agent generation; refund slot on failure."""
    try:
        orchestrator_cls = _get_orchestrator_class()
        orchestrator = orchestrator_cls()
        await orchestrator.run_generation_pipeline(
            project_id=project_id,
            user_id=user_id,
            user_prompt=user_prompt,
            job_id=job_id,
            max_test_retries=max_test_retries,
            resume_execution_id=resume_execution_id,
        )
    except Exception:
        # Failed generation must NOT consume user's daily generation allowance
        try:
            async with AsyncSessionLocal() as db:
                await UsageLimitService().release_generation_slot(db, user_id)
                await db.commit()
        except Exception:
            pass


@router.post("/{project_id}/generate")
async def generate_website(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: Optional[GenerateRequest] = Body(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Trigger autonomous multi-agent website generation (Planner -> Builder -> Playwright Tester -> SEO/GEO).
    Enforces atomic daily generation allowance (1/day, resets 12:00 AM Asia/Kolkata).
    """
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    user_prompt = payload.prompt.strip() if payload and payload.prompt else None

    brief_result = await db.execute(
        select(BusinessBrief).where(BusinessBrief.project_id == project_id)
    )
    if not brief_result.scalar_one_or_none() and not user_prompt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Project has no business brief. Submit /brief or provide a natural-language prompt.",
        )

    # Verify LangGraph orchestrator can load before reserving a daily generation slot
    _get_orchestrator_class()

    # Atomic daily generation allowance check & reservation
    await UsageLimitService().reserve_generation_slot(db, current_user.id)
    await db.commit()

    max_retries = max(0, min(3, payload.max_test_retries)) if payload else 2
    job, is_new = await job_store.enqueue_job_async(
        project_id,
        "generate",
        payload={
            "user_id": str(current_user.id),
            "prompt": user_prompt,
            "max_test_retries": max_retries,
        },
        prevent_duplicate=True,
    )
    if not is_new:
        # Duplicate active job already running; refund the slot we just reserved
        await UsageLimitService().release_generation_slot(db, current_user.id)
        await db.commit()
        return {
            "job_id": job["job_id"],
            "status": job.get("status", "running"),
            "message": "Generation job already in progress for this project.",
        }

    # In local dev without a separate Redis worker process, also run via FastAPI BackgroundTasks
    from app.services.redis_client import get_redis_client
    redis_client = await get_redis_client()
    if redis_client is None:
        background_tasks.add_task(
            _run_orchestrated_generation,
            job["job_id"],
            project_id,
            current_user.id,
            user_prompt,
            max_retries,
        )

    return {
        "job_id": job["job_id"],
        "status": "generating",
        "message": "Autonomous multi-agent website generation started.",
    }


@router.post("/{project_id}/generate/resume")
async def resume_website_generation(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Resume an interrupted or partially complete generation from saved checkpoints without consuming a new daily slot."""
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    from app.models.agentic import AgentExecution
    exe_res = await db.execute(
        select(AgentExecution)
        .where(AgentExecution.project_id == project_id, AgentExecution.workflow_type == "generate")
        .order_by(AgentExecution.created_at.desc())
        .limit(1)
    )
    last_exe = exe_res.scalar_one_or_none()
    if not last_exe:
        raise HTTPException(status_code=404, detail="No previous generation execution found to resume.")

    _get_orchestrator_class()

    job, is_new = await job_store.enqueue_job_async(
        project_id,
        "generate",
        payload={
            "user_id": str(current_user.id),
            "prompt": last_exe.input_prompt,
            "max_test_retries": 2,
            "resume_execution_id": str(last_exe.id),
        },
        prevent_duplicate=True,
    )
    if not is_new:
        return {
            "job_id": job["job_id"],
            "status": job.get("status", "running"),
            "message": "Generation job already in progress for this project.",
        }

    from app.services.redis_client import get_redis_client
    redis_client = await get_redis_client()
    if redis_client is None:
        background_tasks.add_task(
            _run_orchestrated_generation,
            job["job_id"],
            project_id,
            current_user.id,
            last_exe.input_prompt,
            2,
            last_exe.id,
        )

    return {
        "job_id": job["job_id"],
        "status": "resuming",
        "message": "Resuming website generation from last checkpoint.",
    }
