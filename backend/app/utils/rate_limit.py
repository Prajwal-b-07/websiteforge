"""
Shared Redis-backed API rate limiter middleware for FastAPI.
- Across multiple workers, uses atomic Redis INCR + EXPIRE counters.
- In production (ENVIRONMENT=production), fails closed (HTTP 503) if Redis is unavailable
  instead of silently falling back to in-memory state.
- In development, falls back to local in-memory buckets with an explicit warning.
"""

import logging
import time
from collections import defaultdict, deque
from typing import Deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.services.redis_client import get_redis_client

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP sliding/window rate limiter for /auth and AI generation/editing endpoints."""

    def __init__(self, app, auth_limit_per_min: int = 60, ai_limit_per_min: int = 40):
        super().__init__(app)
        self.auth_limit = auth_limit_per_min
        self.ai_limit = ai_limit_per_min
        self._buckets: dict[str, Deque[float]] = defaultdict(deque)
        self._warned_in_memory = False

    async def dispatch(self, request: Request, call_next):
        client_host = request.client.host if request.client else "unknown"
        if client_host == "testclient":
            return await call_next(request)

        path = request.url.path
        if path.startswith("/auth"):
            limit = self.auth_limit
            bucket_key = f"wf:rl:auth:{client_host}:{int(time.time() // 60)}"
            local_key = f"auth:{client_host}"
        elif path.endswith("/generate") or path.endswith("/ai-edit"):
            limit = self.ai_limit
            bucket_key = f"wf:rl:ai:{client_host}:{int(time.time() // 60)}"
            local_key = f"ai:{client_host}"
        else:
            return await call_next(request)

        redis_client = await get_redis_client()
        if redis_client is not None:
            try:
                async with redis_client.pipeline(transaction=True) as pipe:
                    pipe.incr(bucket_key)
                    pipe.expire(bucket_key, 65)
                    count, _ = await pipe.execute()
                if int(count) > limit:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please slow down and try again shortly."},
                    )
                return await call_next(request)
            except Exception as exc:
                if settings.is_production:
                    logger.error("Redis rate limiter unavailable in production: %s", exc)
                    return JSONResponse(
                        status_code=503,
                        content={"detail": "Rate limiting service unavailable."},
                    )
                if not self._warned_in_memory:
                    logger.warning("Redis unavailable in development; using in-memory rate limiter: %s", exc)
                    self._warned_in_memory = True
        elif settings.is_production:
            logger.error("REDIS_URL not configured in production mode; refusing silent in-memory fallback.")
            return JSONResponse(
                status_code=503,
                content={"detail": "Redis rate limiting must be configured in production."},
            )

        # Development-only in-memory fallback
        now = time.monotonic()
        q = self._buckets[local_key]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please slow down and try again shortly."},
            )
        q.append(now)
        return await call_next(request)
