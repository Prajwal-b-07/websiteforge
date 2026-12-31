"""
Standalone Redis Background Worker for WebsiteForge.
Run in production with:
    python -m app.worker
Processes queued generation jobs from `wf:queue:jobs` with bounded retries and failure recovery.
"""

import asyncio
import logging
import uuid

from app.agents.orchestrator import AgentOrchestrator
from app.database import AsyncSessionLocal
from app.services.job_store import job_store
from app.services.redis_client import ping_redis
from app.services.usage_service import UsageLimitService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("websiteforge.worker")


async def process_one_job(job: dict) -> None:
    job_id = job["job_id"]
    job_type = job.get("job_type")
    payload = job.get("payload") or {}
    project_id = uuid.UUID(job["project_id"])

    if job_type != "generate":
        await job_store.update_job_async(job_id, "failed", error=f"Unsupported job_type: {job_type}")
        return

    user_id = uuid.UUID(payload["user_id"])
    user_prompt = payload.get("prompt")
    max_test_retries = int(payload.get("max_test_retries", 2))

    await job_store.update_job_async(job_id, "running", "Worker picked up autonomous generation job...")
    orchestrator = AgentOrchestrator()
    try:
        result = await orchestrator.run_generation_pipeline(
            project_id=project_id,
            user_id=user_id,
            user_prompt=user_prompt,
            job_id=job_id,
            max_test_retries=max_test_retries,
        )
        await job_store.update_job_async(job_id, "completed", "Autonomous website generation completed.", result=result)
    except Exception as exc:
        logger.exception("Worker job %s failed", job_id)
        requeued = await job_store.requeue_for_retry_async(job_id, str(exc))
        if not requeued:
            # Refund generation slot only when permanently failed
            try:
                async with AsyncSessionLocal() as db:
                    await UsageLimitService().release_generation_slot(db, user_id)
                    await db.commit()
            except Exception:
                pass


async def run_worker() -> None:
    ok, err = await ping_redis()
    if not ok:
        raise RuntimeError(f"Cannot start WebsiteForge worker without Redis: {err}")
    logger.info("WebsiteForge Redis worker started. Listening on wf:queue:jobs...")
    while True:
        job = await job_store.pop_next_job_async(timeout_seconds=5)
        if job:
            await process_one_job(job)


if __name__ == "__main__":
    asyncio.run(run_worker())
