"""
Async Redis client manager for WebsiteForge.
Supports shared rate limiting and persistent background job queuing across workers.
"""

import logging
from typing import Optional
import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

_redis_client: Optional[aioredis.Redis] = None
_test_override_client: Optional[aioredis.Redis] = None


def set_redis_client_for_tests(client: Optional[aioredis.Redis]) -> None:
    """Inject a fake/test Redis client during automated testing."""
    global _test_override_client
    _test_override_client = client


async def get_redis_client() -> Optional[aioredis.Redis]:
    """Return an active async Redis client if REDIS_URL is configured, else None."""
    if _test_override_client is not None:
        return _test_override_client

    if not settings.REDIS_URL:
        return None

    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
    return _redis_client


async def ping_redis() -> tuple[bool, Optional[str]]:
    """Check Redis connectivity for health/readiness probes."""
    client = await get_redis_client()
    if client is None:
        return False, "REDIS_URL not configured"
    try:
        pong = await client.ping()
        return bool(pong), None
    except Exception as exc:
        return False, str(exc)


async def close_redis_client() -> None:
    global _redis_client
    if _redis_client is not None:
        try:
            await _redis_client.aclose()
        except Exception:
            pass
        _redis_client = None
