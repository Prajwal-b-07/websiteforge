"""
Persistent Background Job Store & Queue.
- Uses Redis (wf:job:{job_id}, wf:queue:jobs, wf:active_project_job:{project_id}) when REDIS_URL is available
  so multiple backend workers and separate worker processes share job state, retries, and duplicate prevention.
- Preserves synchronous/in-memory compatibility for unit tests and local dev when Redis is not running.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import settings
from app.services.redis_client import get_redis_client

logger = logging.getLogger(__name__)

JOB_TTL_SECONDS = 86400  # 24 hours


class JobStore:
    """Dual-mode JobStore: Redis-backed in production/Redis-enabled dev, in-memory fallback in local dev/tests."""

    def __init__(self):
        self._jobs: dict[str, dict[str, Any]] = {}
        self._active_project_jobs: dict[str, str] = {}

    def _new_job_dict(
        self,
        project_id: uuid.UUID,
        job_type: str,
        payload: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        return {
            "job_id": job_id,
            "project_id": str(project_id),
            "job_type": job_type,
            "status": "pending",
            "stage": "queued",
            "progress_pct": 0,
            "current_agent": None,
            "completed_tasks": [],
            "pending_tasks": ["planner", "builder", "tester", "seo_geo"],
            "completion_status": None,
            "message": f"{job_type} job queued.",
            "result": None,
            "error": None,
            "retries": 0,
            "max_retries": settings.JOB_MAX_RETRIES,
            "payload": payload or {},
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    def create_job(self, project_id: uuid.UUID, job_type: str) -> dict[str, Any]:
        """Synchronous helper preserved for existing routers/tests."""
        job = self._new_job_dict(project_id, job_type)
        self._jobs[job["job_id"]] = job
        return job

    def update_job(
        self,
        job_id: str,
        status: str,
        message: Optional[str] = None,
        result: Optional[Any] = None,
        error: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        job = self._jobs.get(job_id)
        if not job:
            return None
        job["status"] = status
        if stage is not None:
            job["stage"] = stage
        if message is not None:
            job["message"] = message
        if result is not None:
            job["result"] = result
        if error is not None:
            job["error"] = error
        job["updated_at"] = datetime.now(timezone.utc).isoformat()
        return job

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        return self._jobs.get(job_id)

    # --- Async Redis-backed methods ---

    async def enqueue_job_async(
        self,
        project_id: uuid.UUID,
        job_type: str,
        payload: Optional[dict[str, Any]] = None,
        prevent_duplicate: bool = True,
    ) -> tuple[dict[str, Any], bool]:
        """
        Persist job state in Redis (or in-memory in dev) and enqueue for worker execution.
        Returns (job_dict, is_new_job). Prevents duplicate active jobs per project.
        """
        redis_client = await get_redis_client()
        pid_str = str(project_id)

        if redis_client is not None:
            active_key = f"wf:active_project_job:{pid_str}:{job_type}"
            if prevent_duplicate:
                existing_id = await redis_client.get(active_key)
                if existing_id:
                    existing_raw = await redis_client.get(f"wf:job:{existing_id}")
                    if existing_raw:
                        existing_job = json.loads(existing_raw)
                        if existing_job.get("status") in ("pending", "running"):
                            return existing_job, False

            job = self._new_job_dict(project_id, job_type, payload=payload)
            self._jobs[job["job_id"]] = job
            async with redis_client.pipeline(transaction=True) as pipe:
                pipe.setex(f"wf:job:{job['job_id']}", JOB_TTL_SECONDS, json.dumps(job))
                if prevent_duplicate:
                    pipe.setex(active_key, 1800, job["job_id"])
                pipe.rpush("wf:queue:jobs", job["job_id"])
                await pipe.execute()
            return job, True

        if settings.is_production:
            raise RuntimeError("Redis job queue is required in production mode.")

        # Local dev fallback
        if prevent_duplicate:
            active_id = self._active_project_jobs.get(f"{pid_str}:{job_type}")
            if active_id and active_id in self._jobs:
                if self._jobs[active_id].get("status") in ("pending", "running"):
                    return self._jobs[active_id], False

        job = self._new_job_dict(project_id, job_type, payload=payload)
        self._jobs[job["job_id"]] = job
        self._active_project_jobs[f"{pid_str}:{job_type}"] = job["job_id"]
        return job, True

    async def update_job_async(
        self,
        job_id: str,
        status: str,
        message: Optional[str] = None,
        result: Optional[Any] = None,
        error: Optional[str] = None,
        retries: Optional[int] = None,
        stage: Optional[str] = None,
        progress_pct: Optional[int] = None,
        current_agent: Optional[str] = None,
        completed_tasks: Optional[list[str]] = None,
        pending_tasks: Optional[list[str]] = None,
        completion_status: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        job = await self.get_job_async(job_id)
        if not job:
            return None
        job["status"] = status
        if stage is not None:
            job["stage"] = stage
        if progress_pct is not None:
            job["progress_pct"] = max(0, min(100, int(progress_pct)))
        if current_agent is not None:
            job["current_agent"] = current_agent
        if completed_tasks is not None:
            job["completed_tasks"] = completed_tasks
        if pending_tasks is not None:
            job["pending_tasks"] = pending_tasks
        if completion_status is not None:
            job["completion_status"] = completion_status
        if message is not None:
            job["message"] = message
        if result is not None:
            job["result"] = result
        if error is not None:
            job["error"] = error
        if retries is not None:
            job["retries"] = retries
        job["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._jobs[job_id] = job

        redis_client = await get_redis_client()
        if redis_client is not None:
            try:
                async with redis_client.pipeline(transaction=True) as pipe:
                    pipe.setex(f"wf:job:{job_id}", JOB_TTL_SECONDS, json.dumps(job))
                    if status in ("completed", "failed", "cancelled"):
                        pipe.delete(f"wf:active_project_job:{job['project_id']}:{job['job_type']}")
                    await pipe.execute()
            except Exception as exc:
                logger.warning("Failed to persist job update to Redis: %s", exc)
        return job

    async def cancel_job_async(self, job_id: str) -> Optional[dict[str, Any]]:
        """Mark a pending or running job as cancelled."""
        job = await self.get_job_async(job_id)
        if not job:
            return None
        if job.get("status") in ("completed", "failed", "cancelled"):
            return job
        return await self.update_job_async(
            job_id,
            status="cancelled",
            stage="cancelled",
            message="Generation job cancelled by user.",
        )

    async def is_cancelled_async(self, job_id: Optional[str]) -> bool:
        if not job_id:
            return False
        job = await self.get_job_async(job_id)
        return bool(job and job.get("status") == "cancelled")

    def get_queue_summary(self) -> dict[str, Any]:
        """Return lightweight counts of active, pending, and failed jobs for Admin AI monitoring."""
        jobs = list(self._jobs.values())
        active = [j for j in jobs if j.get("status") == "running"]
        pending = [j for j in jobs if j.get("status") == "pending"]
        failed = [j for j in jobs if j.get("status") == "failed"]
        return {
            "active_jobs": len(active),
            "queued_jobs": len(pending),
            "failed_jobs": len(failed),
            "total_tracked_jobs": len(jobs),
        }

    async def get_job_async(self, job_id: str) -> Optional[dict[str, Any]]:
        redis_client = await get_redis_client()
        if redis_client is not None:
            try:
                raw = await redis_client.get(f"wf:job:{job_id}")
                if raw:
                    parsed = json.loads(raw)
                    self._jobs[job_id] = parsed
                    return parsed
            except Exception as exc:
                logger.warning("Failed to read job from Redis: %s", exc)
        return self._jobs.get(job_id)

    async def pop_next_job_async(self, timeout_seconds: int = 5) -> Optional[dict[str, Any]]:
        """Blocking pop for the standalone Redis background worker."""
        redis_client = await get_redis_client()
        if redis_client is None:
            return None
        res = await redis_client.blpop("wf:queue:jobs", timeout=timeout_seconds)
        if not res:
            return None
        _, job_id = res
        return await self.get_job_async(job_id)

    async def requeue_for_retry_async(self, job_id: str, error_msg: str) -> bool:
        """Requeue a failed job if retries < max_retries; otherwise mark permanently failed."""
        job = await self.get_job_async(job_id)
        if not job:
            return False
        retries = int(job.get("retries", 0))
        max_retries = int(job.get("max_retries", settings.JOB_MAX_RETRIES))
        if retries < max_retries:
            await self.update_job_async(
                job_id,
                "pending",
                message=f"Retrying job ({retries + 1}/{max_retries}) after error.",
                error=error_msg,
                retries=retries + 1,
            )
            redis_client = await get_redis_client()
            if redis_client is not None:
                await redis_client.rpush("wf:queue:jobs", job_id)
            return True
        await self.update_job_async(job_id, "failed", error=error_msg)
        return False


job_store = JobStore()
