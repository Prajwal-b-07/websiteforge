"""
Gemini Multi-Key & Project Quota Manager.
- Stores encrypted Gemini API keys (AES-256-GCM) grouped by Google Cloud project ID.
- Treats all keys belonging to the same Google Cloud project as ONE shared quota pool.
- Coordinates project-level cooldowns and health status across workers via PostgreSQL + Redis.
- Classifies provider errors structurally (429 RPM/TPM, daily quota, 401/403 auth, 5xx, network, DNS, timeout, model, context-length).
"""

import asyncio
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from google import genai
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.ai_infrastructure import AiFailoverEvent, GeminiApiKey, GeminiProject
from app.services.redis_client import get_redis_client
from app.utils.secret_crypto import decrypt_secret, encrypt_secret, mask_api_key, rotate_ciphertext

logger = logging.getLogger(__name__)


def classify_gemini_error(exc: Exception) -> tuple[str, Optional[float], str]:
    """
    Classify a Gemini/provider exception into:
      (error_category, retry_after_seconds, health_status_for_project)
    """
    err = str(exc)
    lower = err.lower()

    retry_after: Optional[float] = None
    m = re.search(r"retry(?:Delay|_after| in)['\":\s]+([0-9]+(?:\.[0-9]+)?)\s*s", err, re.IGNORECASE)
    if m:
        try:
            retry_after = float(m.group(1))
        except ValueError:
            retry_after = None

    if isinstance(exc, asyncio.TimeoutError) or "timeout" in lower or "timed out" in lower:
        return "timeout", None, "unavailable"
    if "401" in err or "403" in err or "api_key_invalid" in lower or "permission_denied" in lower or "unauthenticated" in lower:
        if "billing" in lower:
            return "billing_restricted", None, "quota_exhausted"
        return "auth_error", None, "auth_error"
    if any(tok in err for tok in ("PerDay", "GenerateRequestsPerDay", "FreeTier")) or (
        retry_after is not None and retry_after > 120.0
    ):
        return "quota_exhausted", retry_after or 3600.0, "quota_exhausted"
    if "tokens per minute" in lower or "tpm" in lower:
        return "rate_limit_tpm", retry_after or 60.0, "rate_limited"
    if "429" in err or "resource_exhausted" in lower or "requests per minute" in lower or "rpm" in lower:
        return "rate_limit_rpm", retry_after or 60.0, "rate_limited"
    if "not found" in lower or "model" in lower and "unavailable" in lower:
        return "model_unavailable", None, "healthy"
    if "context" in lower and ("length" in lower or "token limit" in lower):
        return "context_length", None, "healthy"
    if any(code in err for code in ("500", "502", "503", "UNAVAILABLE", "INTERNAL")):
        return "provider_5xx", retry_after or 30.0, "unavailable"
    if "dns" in lower or "name resolution" in lower or "getaddrinfo" in lower:
        return "dns_error", 60.0, "unavailable"
    if "connect" in lower or "network" in lower or "socket" in lower:
        return "network_error", 30.0, "unavailable"
    return "provider_error", 30.0, "unavailable"


def _scrub_secret(msg: str, raw_key: Optional[str] = None) -> str:
    cleaned = str(msg)
    if raw_key:
        cleaned = cleaned.replace(raw_key, "[REDACTED]")
    if settings.GEMINI_API_KEY:
        cleaned = cleaned.replace(settings.GEMINI_API_KEY, "[REDACTED]")
    cleaned = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED]", cleaned)
    return cleaned[:800]


class GeminiKeyManager:
    """Manages Gemini projects, encrypted keys, shared cooldowns, and priority selection."""

    COOLDOWN_PREFIX = "wf:gemini:cooldown:"

    async def _is_project_in_redis_cooldown(self, project_identifier: str) -> bool:
        redis_client = await get_redis_client()
        if redis_client is None:
            return False
        try:
            return bool(await redis_client.get(f"{self.COOLDOWN_PREFIX}{project_identifier}"))
        except Exception:
            return False

    async def _set_project_redis_cooldown(self, project_identifier: str, seconds: int) -> None:
        redis_client = await get_redis_client()
        if redis_client is None or seconds <= 0:
            return
        try:
            await redis_client.setex(f"{self.COOLDOWN_PREFIX}{project_identifier}", int(seconds), "1")
        except Exception:
            pass

    async def _clear_project_redis_cooldown(self, project_identifier: str) -> None:
        redis_client = await get_redis_client()
        if redis_client is None:
            return
        try:
            await redis_client.delete(f"{self.COOLDOWN_PREFIX}{project_identifier}")
        except Exception:
            pass

    async def get_eligible_project_candidates(
        self,
        db: AsyncSession,
        load_balance: bool = False,
    ) -> list[dict[str, Any]]:
        """
        Return ordered list of eligible Gemini project candidates:
        [{project_id, project_identifier, key_id, api_key, masked_key, model, priority}]
        Keys in the same Google Cloud project share one quota pool.
        """
        now = datetime.now(timezone.utc)
        res = await db.execute(
            select(GeminiProject)
            .options(selectinload(GeminiProject.keys))
            .where(GeminiProject.is_enabled == True)  # noqa: E712
            .order_by(GeminiProject.priority.asc(), GeminiProject.observed_requests.asc())
        )
        projects = res.scalars().all()

        candidates: list[dict[str, Any]] = []
        for proj in projects:
            if proj.health_status == "auth_error":
                continue
            if proj.cooldown_until is not None:
                cu = proj.cooldown_until if proj.cooldown_until.tzinfo else proj.cooldown_until.replace(tzinfo=timezone.utc)
                if cu > now:
                    continue
            if await self._is_project_in_redis_cooldown(proj.project_identifier):
                continue

            enabled_keys = [k for k in (proj.keys or []) if k.is_enabled]
            if not enabled_keys:
                continue
            enabled_keys.sort(key=lambda k: k.priority)
            chosen_key = enabled_keys[0]
            try:
                raw_key = decrypt_secret(chosen_key.encrypted_key)
            except Exception as exc:
                logger.error("Failed to decrypt Gemini key %s: %s", chosen_key.id, exc)
                continue

            candidates.append(
                {
                    "project_id": proj.id,
                    "project_identifier": proj.project_identifier,
                    "display_name": proj.display_name,
                    "key_id": chosen_key.id,
                    "key_label": chosen_key.label,
                    "api_key": raw_key,
                    "masked_key": chosen_key.masked_key,
                    "model": chosen_key.preferred_model or proj.preferred_model or settings.GEMINI_MODEL,
                    "priority": proj.priority,
                    "observed_requests": proj.observed_requests,
                }
            )

        if load_balance and len(candidates) > 1:
            # Among projects sharing the top priority, prefer the least-used one
            top_prio = candidates[0]["priority"]
            top_group = sorted(
                [c for c in candidates if c["priority"] == top_prio],
                key=lambda c: c["observed_requests"],
            )
            rest = [c for c in candidates if c["priority"] != top_prio]
            candidates = top_group + rest

        # Env-configured fallback if no DB projects exist yet
        if not candidates and settings.GEMINI_API_KEY and "your-gemini-api-key" not in settings.GEMINI_API_KEY:
            if not await self._is_project_in_redis_cooldown("env-default"):
                candidates.append(
                    {
                        "project_id": None,
                        "project_identifier": "env-default",
                        "display_name": "Environment Default Project",
                        "key_id": None,
                        "key_label": "ENV GEMINI_API_KEY",
                        "api_key": settings.GEMINI_API_KEY,
                        "masked_key": mask_api_key(settings.GEMINI_API_KEY),
                        "model": settings.GEMINI_MODEL,
                        "priority": 100,
                        "observed_requests": 0,
                    }
                )

        return candidates

    async def record_project_success(
        self,
        db: AsyncSession,
        project_id: Optional[uuid.UUID],
        project_identifier: str,
        key_id: Optional[uuid.UUID],
        tokens_used: Optional[int] = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        await self._clear_project_redis_cooldown(project_identifier)

        if project_id is not None:
            proj = (
                await db.execute(select(GeminiProject).where(GeminiProject.id == project_id))
            ).scalar_one_or_none()
            if proj:
                was_degraded = proj.health_status in ("rate_limited", "quota_exhausted", "unavailable")
                proj.health_status = "healthy"
                proj.cooldown_until = None
                proj.last_success_at = now
                proj.last_error_category = None
                proj.last_error_message = None
                proj.observed_requests += 1
                if tokens_used:
                    proj.observed_tokens += int(tokens_used)
                if was_degraded:
                    db.add(
                        AiFailoverEvent(
                            event_type="project_recovered",
                            source_provider="gemini",
                            source_project_identifier=proj.project_identifier,
                            reason=f"Gemini Project '{proj.project_identifier}' recovered and is healthy.",
                        )
                    )

        if key_id is not None:
            key = (
                await db.execute(select(GeminiApiKey).where(GeminiApiKey.id == key_id))
            ).scalar_one_or_none()
            if key:
                key.last_success_at = now
                key.last_error_category = None
                key.last_error_message = None
                key.total_requests += 1
                if tokens_used:
                    key.total_tokens += int(tokens_used)

    async def record_project_failure(
        self,
        db: AsyncSession,
        project_id: Optional[uuid.UUID],
        project_identifier: str,
        key_id: Optional[uuid.UUID],
        exc: Exception,
        raw_key: Optional[str] = None,
        task_type: Optional[str] = None,
        agent_name: Optional[str] = None,
    ) -> tuple[str, Optional[float]]:
        category, retry_after, health_status = classify_gemini_error(exc)
        now = datetime.now(timezone.utc)
        scrubbed = _scrub_secret(str(exc), raw_key=raw_key)

        cooldown_sec = int(retry_after or 0)
        if category == "quota_exhausted":
            cooldown_sec = max(cooldown_sec, 3600)
        elif category in ("rate_limit_rpm", "rate_limit_tpm"):
            cooldown_sec = max(cooldown_sec, 60)
        elif category in ("provider_5xx", "network_error", "dns_error", "timeout"):
            cooldown_sec = max(cooldown_sec, 30)

        if cooldown_sec > 0:
            await self._set_project_redis_cooldown(project_identifier, cooldown_sec)

        if project_id is not None:
            proj = (
                await db.execute(select(GeminiProject).where(GeminiProject.id == project_id))
            ).scalar_one_or_none()
            if proj:
                proj.health_status = health_status
                proj.last_failure_at = now
                proj.last_error_category = category
                proj.last_error_message = scrubbed
                if cooldown_sec > 0:
                    proj.cooldown_until = now + timedelta(seconds=cooldown_sec)

        if key_id is not None:
            key = (
                await db.execute(select(GeminiApiKey).where(GeminiApiKey.id == key_id))
            ).scalar_one_or_none()
            if key:
                key.last_failure_at = now
                key.last_error_category = category
                key.last_error_message = scrubbed

        ev_type = "auth_alert" if category == "auth_error" else "project_cooldown"
        db.add(
            AiFailoverEvent(
                event_type=ev_type,
                source_provider="gemini",
                source_project_identifier=project_identifier,
                task_type=task_type,
                agent_name=agent_name,
                error_category=category,
                reason=f"Gemini Project '{project_identifier}' failed ({category}): {scrubbed[:240]}",
            )
        )
        return category, float(cooldown_sec) if cooldown_sec else None

    async def add_key(
        self,
        db: AsyncSession,
        label: str,
        api_key: str,
        project_identifier: str,
        project_display_name: Optional[str] = None,
        priority: int = 10,
        preferred_model: Optional[str] = None,
        is_enabled: bool = True,
        created_by: Optional[uuid.UUID] = None,
    ) -> GeminiApiKey:
        clean_pid = project_identifier.strip()
        proj = (
            await db.execute(select(GeminiProject).where(GeminiProject.project_identifier == clean_pid))
        ).scalar_one_or_none()
        if proj is None:
            proj = GeminiProject(
                project_identifier=clean_pid,
                display_name=(project_display_name or clean_pid).strip(),
                priority=priority,
                is_enabled=True,
                health_status="unknown",
                preferred_model=preferred_model or settings.GEMINI_MODEL,
            )
            db.add(proj)
            await db.flush()

        encrypted, ver = encrypt_secret(api_key)
        key_row = GeminiApiKey(
            project_id=proj.id,
            label=label.strip(),
            encrypted_key=encrypted,
            key_version=ver,
            masked_key=mask_api_key(api_key),
            priority=priority,
            is_enabled=is_enabled,
            preferred_model=preferred_model or proj.preferred_model,
            created_by=created_by,
        )
        db.add(key_row)
        await db.flush()
        return key_row

    async def test_key(self, db: AsyncSession, key_id: uuid.UUID) -> dict[str, Any]:
        key_row = (
            await db.execute(
                select(GeminiApiKey)
                .options(selectinload(GeminiApiKey.project))
                .where(GeminiApiKey.id == key_id)
            )
        ).scalar_one_or_none()
        if not key_row:
            raise ValueError("Key not found.")

        raw_key = decrypt_secret(key_row.encrypted_key)
        model_name = key_row.preferred_model or (key_row.project.preferred_model if key_row.project else settings.GEMINI_MODEL)
        client = genai.Client(api_key=raw_key)
        now = datetime.now(timezone.utc)
        try:
            def _ping():
                return client.models.get(model=model_name)

            await asyncio.wait_for(asyncio.to_thread(_ping), timeout=10.0)
            await self.record_project_success(
                db,
                key_row.project_id,
                key_row.project.project_identifier if key_row.project else "unknown",
                key_row.id,
            )
            if key_row.project:
                key_row.project.last_health_check_at = now
            return {"ok": True, "status": "healthy", "model": model_name, "message": "Key verified successfully."}
        except Exception as exc:
            cat, _ = await self.record_project_failure(
                db,
                key_row.project_id,
                key_row.project.project_identifier if key_row.project else "unknown",
                key_row.id,
                exc,
                raw_key=raw_key,
                task_type="key_health_check",
                agent_name="admin",
            )
            if key_row.project:
                key_row.project.last_health_check_at = now
            return {
                "ok": False,
                "status": key_row.project.health_status if key_row.project else "unavailable",
                "error_category": cat,
                "message": _scrub_secret(str(exc), raw_key=raw_key),
            }

    async def rotate_master_keys(self, db: AsyncSession, new_version: Optional[str] = None) -> int:
        keys = (await db.execute(select(GeminiApiKey))).scalars().all()
        rotated = 0
        for row in keys:
            new_ct, ver = rotate_ciphertext(row.encrypted_key, new_version=new_version)
            row.encrypted_key = new_ct
            row.key_version = ver
            rotated += 1
        await db.flush()
        return rotated
