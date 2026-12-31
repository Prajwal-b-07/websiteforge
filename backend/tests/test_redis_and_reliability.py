"""
Tests for Gemini Quota/Rate-Limit Reliability, Redis Shared Rate Limiting,
Production Fail-Closed Behavior, and Redis Persistent Job Queue & Recovery.
"""

import uuid
import fakeredis.aioredis
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

from app.config import settings
from app.services.ai_service import (
    AIService,
    BaseAIProvider,
    GeminiQuotaExhaustedError,
    _is_daily_quota_exhausted,
    _parse_retry_delay_seconds,
)
from app.services.job_store import JobStore
from app.services.redis_client import set_redis_client_for_tests
from app.utils.rate_limit import RateLimitMiddleware


class _DailyQuotaProvider(BaseAIProvider):
    def __init__(self):
        self.calls = 0

    async def generate_content(self, *args, **kwargs):
        self.calls += 1
        raise RuntimeError(
            "429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier exceeded. "
            "retryDelay: 50500s"
        )


class _TransientThenOkProvider(BaseAIProvider):
    def __init__(self):
        self.calls = 0

    async def generate_content(self, *args, **kwargs):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("503 UNAVAILABLE retryDelay: 0.05s")
        return '{"ok": true}', 10, 5


@pytest.mark.asyncio
async def test_gemini_daily_quota_fails_fast_vs_transient_backoff():
    assert _is_daily_quota_exhausted("GenerateRequestsPerDayPerProjectPerModel-FreeTier") is True
    assert _parse_retry_delay_seconds("retryDelay: 12.5s") == 12.5

    daily_provider = _DailyQuotaProvider()
    ai_daily = AIService(provider=daily_provider)
    with pytest.raises(GeminiQuotaExhaustedError):
        await ai_daily.call_gemini("test", operation="test_daily")
    # Must NOT retry daily quota exhaustion
    assert daily_provider.calls == 1

    transient_provider = _TransientThenOkProvider()
    ai_ok = AIService(provider=transient_provider)
    res = await ai_ok.call_gemini("test", operation="test_transient")
    assert res == {"ok": True}
    assert transient_provider.calls == 2


@pytest.mark.asyncio
async def test_redis_shared_rate_limiting_across_workers_and_prod_fail_closed(monkeypatch):
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    set_redis_client_for_tests(fake_redis)

    def _build_worker_app():
        a = FastAPI()
        a.add_middleware(RateLimitMiddleware, auth_limit_per_min=3, ai_limit_per_min=3)

        @a.post("/auth/ping")
        async def ping():
            return {"ok": True}

        return a

    worker1 = _build_worker_app()
    worker2 = _build_worker_app()

    try:
        async with AsyncClient(transport=ASGITransport(app=worker1), base_url="http://w1") as c1, \
                   AsyncClient(transport=ASGITransport(app=worker2), base_url="http://w2") as c2:
            # 2 requests to worker1 + 1 request to worker2 = 3 allowed across shared Redis
            assert (await c1.post("/auth/ping")).status_code == 200
            assert (await c2.post("/auth/ping")).status_code == 200
            assert (await c1.post("/auth/ping")).status_code == 200
            # 4th request to worker2 is blocked (429) because state is shared in Redis
            assert (await c2.post("/auth/ping")).status_code == 429

        # In production mode with Redis unavailable, MUST fail closed (503), no silent in-memory fallback
        set_redis_client_for_tests(None)
        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        monkeypatch.setattr(settings, "REDIS_URL", "")
        async with AsyncClient(transport=ASGITransport(app=worker1), base_url="http://w1") as c1:
            res = await c1.post("/auth/ping")
            assert res.status_code == 503
    finally:
        set_redis_client_for_tests(None)
        await fake_redis.aclose()


@pytest.mark.asyncio
async def test_redis_job_persistence_duplicate_prevention_and_retries():
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    set_redis_client_for_tests(fake_redis)
    try:
        store_worker_a = JobStore()
        store_worker_b = JobStore()
        pid = uuid.uuid4()

        # Enqueue job from Worker A
        job, is_new = await store_worker_a.enqueue_job_async(pid, "generate", payload={"user_id": str(uuid.uuid4())})
        assert is_new is True
        job_id = job["job_id"]

        # Duplicate enqueue for same active project returns existing job (is_new=False)
        dup_job, dup_is_new = await store_worker_b.enqueue_job_async(pid, "generate")
        assert dup_is_new is False
        assert dup_job["job_id"] == job_id

        # Worker B reads persisted job state from Redis
        fetched = await store_worker_b.get_job_async(job_id)
        assert fetched is not None
        assert fetched["status"] == "pending"

        # Bounded retries: 1st & 2nd failures requeue; 3rd failure marks permanently failed
        assert await store_worker_b.requeue_for_retry_async(job_id, "transient error 1") is True
        assert await store_worker_b.requeue_for_retry_async(job_id, "transient error 2") is True
        assert await store_worker_b.requeue_for_retry_async(job_id, "final error 3") is False

        final_job = await store_worker_a.get_job_async(job_id)
        assert final_job["status"] == "failed"
        assert final_job["retries"] == 2
    finally:
        set_redis_client_for_tests(None)
        await fake_redis.aclose()
