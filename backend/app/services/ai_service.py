"""
Unified AI Service & Multi-Provider Router for WebsiteForge.
Combines:
- Gemini Multi-Key & Project Quota Manager (priority selection, shared project cooldowns, multi-project failover)
- Gemini Token Budget Controller (actual token accounting, daily/monthly targets, hard caps, emergency disable)
- OllamaProvider (local/remote routine coding & fallback)
- Bounded escalation from Ollama -> Gemini on validation failure
- Idempotent PostgreSQL telemetry & failover event logging
"""

import asyncio
import hashlib
import json
import logging
import random
import re
import time
import uuid
from abc import ABC, abstractmethod
from contextvars import ContextVar
from typing import Any, AsyncIterator, Callable, Optional, Type

from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.admin import ApiTelemetryLog, SystemSetting
from app.models.ai_infrastructure import AiFailoverEvent
from app.services.budget_controller import BudgetController
from app.services.gemini_key_manager import GeminiKeyManager, classify_gemini_error
from app.services.ollama_provider import OllamaError, OllamaProvider

logger = logging.getLogger(__name__)

_telemetry_ctx: ContextVar[dict[str, Any]] = ContextVar(
    "telemetry_ctx",
    default={
        "operation": "ai_call",
        "agent_name": None,
        "user_id": None,
        "project_id": None,
        "generation_gemini_calls": 0,
    },
)

DEFAULT_TASK_ROUTING: dict[str, str] = {
    "requirement_understanding": "gemini",
    "complex_planning": "gemini",
    "website_architecture": "gemini",
    "component_generation": "gemini",
    "html_css_generation": "gemini",
    "react_nextjs_generation": "gemini",
    "code_editing": "gemini",
    "bug_fixing": "gemini",
    "refactoring": "gemini",
    "seo_content": "gemini",
    "quality_analysis": "ollama",
}

OPERATION_TO_TASK: dict[str, str] = {
    "brief_analysis": "requirement_understanding",
    "agent_planning": "complex_planning",
    "content_planning": "website_architecture",
    "agent_builder": "html_css_generation",
    "agent_builder_fix": "bug_fixing",
    "agent_editor": "code_editing",
    "agent_seo_geo": "seo_content",
    "agent_testing_analysis": "quality_analysis",
}

OPERATION_TO_AGENT: dict[str, str] = {
    "brief_analysis": "planner",
    "agent_planning": "planner",
    "content_planning": "planner",
    "agent_builder": "builder",
    "agent_builder_fix": "builder",
    "agent_editor": "editor",
    "agent_seo_geo": "seo_geo",
    "agent_testing_analysis": "tester",
}

# Tenant-isolated short-TTL semantic cache (never shared across users/projects)
_SEMANTIC_CACHE: dict[str, tuple[float, Any, dict[str, Any]]] = {}
_SEMANTIC_CACHE_TTL_SEC = 300.0


def set_telemetry_context(
    operation: str,
    user_id: Optional[uuid.UUID | str] = None,
    project_id: Optional[uuid.UUID | str] = None,
    agent_name: Optional[str] = None,
    reset_generation_calls: bool = False,
) -> None:
    """Set current async context metadata for AI telemetry & budget tracking."""
    prev = _telemetry_ctx.get()
    uid = uuid.UUID(str(user_id)) if user_id else prev.get("user_id")
    pid = uuid.UUID(str(project_id)) if project_id else prev.get("project_id")
    gen_calls = 0 if reset_generation_calls else int(prev.get("generation_gemini_calls", 0))
    _telemetry_ctx.set(
        {
            "operation": operation,
            "agent_name": agent_name or OPERATION_TO_AGENT.get(operation) or prev.get("agent_name"),
            "user_id": uid,
            "project_id": pid,
            "generation_gemini_calls": gen_calls,
        }
    )


def reset_generation_gemini_counter() -> None:
    prev = _telemetry_ctx.get()
    _telemetry_ctx.set({**prev, "generation_gemini_calls": 0})


def _scrub_error(msg: str) -> str:
    """Ensure API keys or sensitive tokens never appear in telemetry error logs."""
    cleaned = str(msg)
    if settings.GEMINI_API_KEY:
        cleaned = cleaned.replace(settings.GEMINI_API_KEY, "[REDACTED]")
    if settings.OLLAMA_API_KEY:
        cleaned = cleaned.replace(settings.OLLAMA_API_KEY, "[REDACTED]")
    cleaned = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"AQ\.[0-9A-Za-z\-_]{10,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"Bearer\s+[0-9A-Za-z\-_.=]{8,}", "Bearer [REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned[:1000]


def _strip_code_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = lines[1:-1] if lines and lines[-1].strip() == "```" else lines[1:]
        text = "\n".join(inner).strip()
    return text


SUPPORTED_GEMINI_MODELS = {
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
}

OLLAMA_TASK_TIMEOUTS: dict[str, float] = {
    "requirement_understanding": 60.0,
    "complex_planning": 90.0,
    "website_architecture": 75.0,
    "component_generation": 90.0,
    "html_css_generation": 110.0,
    "react_nextjs_generation": 110.0,
    "code_editing": 80.0,
    "bug_fixing": 75.0,
    "refactoring": 80.0,
    "seo_content": 45.0,
    "quality_analysis": 35.0,
}


def _normalize_gemini_model(model_name: Optional[str]) -> str:
    raw = (model_name or "").strip()
    if raw in SUPPORTED_GEMINI_MODELS:
        return raw
    if raw:
        logger.warning(
            "Configured Gemini model %r is not in SUPPORTED_GEMINI_MODELS; normalizing to 'gemini-2.5-flash'.",
            raw,
        )
    return "gemini-2.5-flash"


def _parse_json_lenient(raw_text: str) -> Any:
    """Parse JSON with fence-stripping, outer-object extraction, and trailing-comma recovery."""
    cleaned = _strip_code_fences(raw_text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Try extracting outermost JSON object or array if surrounded by prose
    first_obj = cleaned.find("{")
    last_obj = cleaned.rfind("}")
    first_arr = cleaned.find("[")
    last_arr = cleaned.rfind("]")

    candidates: list[str] = []
    if first_obj != -1 and last_obj > first_obj:
        candidates.append(cleaned[first_obj : last_obj + 1])
    if first_arr != -1 and last_arr > first_arr:
        candidates.append(cleaned[first_arr : last_arr + 1])

    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            fixed = re.sub(r",\s*([}\]])", r"\1", cand)
            try:
                return json.loads(fixed)
            except json.JSONDecodeError:
                continue

    return json.loads(cleaned)


async def _record_telemetry(
    operation: str,
    model: str,
    status: str,
    response_time_ms: int,
    provider: str = "gemini",
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    thinking_tokens: Optional[int] = None,
    cached_tokens: Optional[int] = None,
    total_tokens: Optional[int] = None,
    estimated_cost_usd: Optional[float] = None,
    gemini_project_id: Optional[uuid.UUID] = None,
    gemini_key_id: Optional[uuid.UUID] = None,
    agent_name: Optional[str] = None,
    task_type: Optional[str] = None,
    fallback_used: bool = False,
    idempotency_key: Optional[str] = None,
    error_category: Optional[str] = None,
    error_message: Optional[str] = None,
    user_id: Optional[uuid.UUID] = None,
    project_id: Optional[uuid.UUID] = None,
) -> None:
    """Persist an ApiTelemetryLog row using a short-lived session; ignore DB unavailability in tests."""

    async def _write():
        async with AsyncSessionLocal() as session:
            if idempotency_key:
                existing = (
                    await session.execute(
                        select(ApiTelemetryLog.id).where(ApiTelemetryLog.idempotency_key == idempotency_key)
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    return
            session.add(
                ApiTelemetryLog(
                    user_id=user_id,
                    project_id=project_id,
                    operation=operation,
                    provider=provider,
                    model=model,
                    status=status,
                    response_time_ms=response_time_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    thinking_tokens=thinking_tokens,
                    cached_tokens=cached_tokens,
                    total_tokens=total_tokens,
                    estimated_cost_usd=estimated_cost_usd,
                    gemini_project_id=gemini_project_id,
                    gemini_key_id=gemini_key_id,
                    agent_name=agent_name,
                    task_type=task_type,
                    fallback_used=fallback_used,
                    idempotency_key=idempotency_key,
                    error_category=error_category,
                    error_message=_scrub_error(error_message) if error_message else None,
                )
            )
            await session.commit()

    try:
        await asyncio.wait_for(_write(), timeout=1.5)
    except Exception:
        pass


class BaseAIProvider(ABC):
    """Provider abstraction so multiple LLM backends can be plugged in without rewriting agents."""

    @abstractmethod
    async def generate_content(
        self,
        prompt: str,
        model_name: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
        tools: Optional[list[Callable[..., Any]]] = None,
        timeout_seconds: float = 45.0,
    ) -> tuple[str, Optional[int], Optional[int]]:
        ...


class GeminiProvider(BaseAIProvider):
    """Google GenAI SDK (`google-genai`) provider supporting multi-key clients and full token metadata."""

    name = "gemini"

    def __init__(self, api_key: str):
        self._api_key = api_key
        self._client = genai.Client(api_key=api_key) if api_key else None

    @property
    def is_configured(self) -> bool:
        return bool(
            self._client is not None
            and self._api_key
            and "your-gemini-api-key" not in self._api_key
        )

    async def generate_with_usage(
        self,
        prompt: str,
        model_name: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
        tools: Optional[list[Callable[..., Any]]] = None,
        timeout_seconds: float = 45.0,
        api_key_override: Optional[str] = None,
    ) -> dict[str, Any]:
        client = genai.Client(api_key=api_key_override) if api_key_override else self._client
        if client is None:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        if len(prompt) > settings.AI_MAX_PROMPT_CHARS:
            raise ValueError(f"Prompt exceeds maximum allowed size ({settings.AI_MAX_PROMPT_CHARS} chars).")

        config_kwargs: dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if json_mode and not tools:
            config_kwargs["response_mime_type"] = "application/json"
        if tools:
            config_kwargs["tools"] = tools

        config = genai_types.GenerateContentConfig(**config_kwargs) if config_kwargs else None

        def _invoke():
            return client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )

        response = await asyncio.wait_for(asyncio.to_thread(_invoke), timeout=timeout_seconds)
        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        completion_tokens = getattr(usage, "candidates_token_count", None) if usage else None
        thinking_tokens = getattr(usage, "thoughts_token_count", None) if usage else None
        cached_tokens = getattr(usage, "cached_content_token_count", None) if usage else None
        total_tokens = getattr(usage, "total_token_count", None) if usage else None
        if total_tokens is None and (prompt_tokens is not None or completion_tokens is not None):
            total_tokens = (prompt_tokens or 0) + (completion_tokens or 0) + (thinking_tokens or 0)

        text = (getattr(response, "text", None) or "").strip()
        if len(text) > settings.AI_MAX_OUTPUT_CHARS:
            text = text[: settings.AI_MAX_OUTPUT_CHARS]

        return {
            "text": text,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "thinking_tokens": thinking_tokens,
            "cached_tokens": cached_tokens,
            "total_tokens": total_tokens,
        }

    async def generate_content(
        self,
        prompt: str,
        model_name: str,
        system_instruction: Optional[str] = None,
        json_mode: bool = False,
        tools: Optional[list[Callable[..., Any]]] = None,
        timeout_seconds: float = 45.0,
    ) -> tuple[str, Optional[int], Optional[int]]:
        res = await self.generate_with_usage(
            prompt=prompt,
            model_name=model_name,
            system_instruction=system_instruction,
            json_mode=json_mode,
            tools=tools,
            timeout_seconds=timeout_seconds,
        )
        return res["text"], res["prompt_tokens"], res["completion_tokens"]


class GeminiQuotaExhaustedError(RuntimeError):
    """Raised when Gemini API daily/project quota is exhausted (do not retry)."""


class AIProviderUnavailableError(RuntimeError):
    """Raised when neither primary nor fallback AI provider can fulfill the request."""


def _parse_retry_delay_seconds(err_str: str) -> Optional[float]:
    m = re.search(r"retry(?:Delay|_after| in)['\":\s]+([0-9]+(?:\.[0-9]+)?)\s*s", err_str, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def _is_daily_quota_exhausted(err_str: str) -> bool:
    if any(tok in err_str for tok in ("PerDay", "GenerateRequestsPerDay", "FreeTier")):
        return True
    delay = _parse_retry_delay_seconds(err_str)
    return delay is not None and delay > 60.0


def _classify_error(exc: Exception) -> str:
    if isinstance(exc, OllamaError):
        return exc.category
    if isinstance(exc, GeminiQuotaExhaustedError):
        return "quota_exhausted"
    if isinstance(exc, asyncio.TimeoutError):
        return "timeout"
    if isinstance(exc, (json.JSONDecodeError, ValidationError)):
        return "malformed_response"
    cat, _, _ = classify_gemini_error(exc)
    return cat


def default_provider_configs() -> dict[str, Any]:
    """Return baseline multi-provider configuration derived from environment settings."""
    return {
        "default_provider": settings.AI_DEFAULT_PROVIDER,
        "fallback_provider": settings.AI_FALLBACK_PROVIDER,
        "providers": {
            "ollama": {
                "enabled": True,
                "model": settings.OLLAMA_MODEL,
                "timeout_seconds": settings.OLLAMA_TIMEOUT,
            },
            "gemini": {
                "enabled": True,
                "model": settings.GEMINI_MODEL,
                "timeout_seconds": 30,
            },
        },
        "task_routing": dict(DEFAULT_TASK_ROUTING),
        "max_concurrent_generations": settings.AI_MAX_CONCURRENT_GENERATIONS,
    }


def merge_provider_configs(stored: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Merge persisted Admin SystemSetting.provider_configs with defaults safely."""
    base = default_provider_configs()
    if not isinstance(stored, dict):
        return base
    if stored.get("default_provider") in ("ollama", "gemini"):
        base["default_provider"] = stored["default_provider"]
    if stored.get("fallback_provider") in ("ollama", "gemini", "none"):
        base["fallback_provider"] = stored["fallback_provider"]
    if isinstance(stored.get("max_concurrent_generations"), int):
        base["max_concurrent_generations"] = max(1, min(20, stored["max_concurrent_generations"]))
    if isinstance(stored.get("providers"), dict):
        for pname in ("ollama", "gemini"):
            if isinstance(stored["providers"].get(pname), dict):
                base["providers"][pname].update(stored["providers"][pname])
    if isinstance(stored.get("task_routing"), dict):
        for k, v in stored["task_routing"].items():
            if k in base["task_routing"] and v in ("ollama", "gemini"):
                base["task_routing"][k] = v
    return base


class AIService:
    """
    Centralized Multi-Provider AI Gateway integrating:
    - Gemini Multi-Key & Project Quota Manager
    - Gemini Token Budget Controller
    - Ollama local/remote provider
    - Task-based routing, failover, bounded escalation & PostgreSQL telemetry
    """

    MAX_RETRIES = 2
    DEFAULT_TIMEOUT_SECONDS = 30.0

    def __init__(
        self,
        provider: Optional[BaseAIProvider] = None,
        ollama_provider: Optional[OllamaProvider] = None,
        gemini_provider: Optional[GeminiProvider] = None,
        key_manager: Optional[GeminiKeyManager] = None,
        budget_controller: Optional[BudgetController] = None,
    ):
        self._injected_provider = provider
        self._explicit_gemini_disabled = gemini_provider is not None and not gemini_provider.is_configured
        self._gemini = gemini_provider or (
            provider if isinstance(provider, GeminiProvider) else GeminiProvider(settings.GEMINI_API_KEY)
        )
        self._ollama = ollama_provider or (
            provider if isinstance(provider, OllamaProvider) else OllamaProvider()
        )
        self._key_manager = key_manager or GeminiKeyManager()
        self._budget = budget_controller or BudgetController()
        self.last_meta: dict[str, Any] = {}

    async def get_runtime_config(self) -> dict[str, Any]:
        """Load admin provider routing overrides from DB when available, else env defaults (5s TTL cache)."""
        now = time.monotonic()
        cached = getattr(self, "_runtime_cfg_cache", None)
        if cached is not None and (now - cached[0]) < 5.0:
            return cached[1]

        async def _load():
            async with AsyncSessionLocal() as session:
                res = await session.execute(select(SystemSetting).where(SystemSetting.id == 1))
                row = res.scalar_one_or_none()
                if row and isinstance(row.provider_configs, dict):
                    return merge_provider_configs(row.provider_configs)
            return None

        try:
            loaded = await asyncio.wait_for(_load(), timeout=1.5)
            if loaded is not None:
                self._runtime_cfg_cache = (now, loaded)
                return loaded
        except Exception:
            pass
        fallback_cfg = default_provider_configs()
        self._runtime_cfg_cache = (now, fallback_cfg)
        return fallback_cfg

    def _resolve_provider_order(
        self,
        config: dict[str, Any],
        task: Optional[str],
        operation: str,
        preferred_provider: Optional[str] = None,
        escalate_to_gemini: bool = False,
    ) -> list[str]:
        if self._injected_provider is not None:
            return ["injected"]

        effective_task = task or OPERATION_TO_TASK.get(operation)
        routing = config.get("task_routing") or DEFAULT_TASK_ROUTING
        primary = (
            "gemini"
            if escalate_to_gemini
            else (
                preferred_provider
                or (routing.get(effective_task) if effective_task else None)
                or config.get("default_provider", "ollama")
            )
        )
        fallback = config.get("fallback_provider", "gemini")

        providers_cfg = config.get("providers") or {}
        candidates: list[str] = []
        for p in (primary, fallback, "ollama", "gemini"):
            if p in ("ollama", "gemini") and p not in candidates:
                if providers_cfg.get(p, {}).get("enabled", True):
                    candidates.append(p)
        return candidates

    def _get_model_for_provider(
        self,
        provider_name: str,
        config: dict[str, Any],
        model_override: Optional[str],
    ) -> str:
        if provider_name == "ollama":
            if model_override:
                return model_override
            return str(
                config.get("providers", {}).get("ollama", {}).get("model")
                or self._ollama.default_model
                or settings.OLLAMA_MODEL
            )
        raw_gemini = model_override or str(
            config.get("providers", {}).get("gemini", {}).get("model")
            or settings.GEMINI_MODEL
        )
        return _normalize_gemini_model(raw_gemini)

    def _resolve_provider_timeout(
        self,
        provider_name: str,
        resolved_task: str,
        config: dict[str, Any],
        caller_timeout: Optional[float],
    ) -> float:
        cfg_timeout = config.get("providers", {}).get(provider_name, {}).get("timeout_seconds")
        if provider_name == "ollama":
            task_default = OLLAMA_TASK_TIMEOUTS.get(resolved_task, float(settings.OLLAMA_TIMEOUT or 120))
            base = float(cfg_timeout or task_default)
            return max(float(caller_timeout or 0.0), task_default, min(base, 180.0))
        return float(caller_timeout or cfg_timeout or self.DEFAULT_TIMEOUT_SECONDS)

    def _cache_key(
        self,
        user_id: Optional[uuid.UUID],
        project_id: Optional[uuid.UUID],
        task: str,
        prompt: str,
    ) -> Optional[str]:
        if not user_id or not project_id:
            return None
        digest = hashlib.sha256(f"{task}::{prompt}".encode("utf-8")).hexdigest()
        return f"{user_id}:{project_id}:{digest}"

    async def _get_gemini_candidates_and_budget(
        self,
        user_id: Optional[uuid.UUID],
        gen_calls: int,
        task_type: str,
        agent_name: Optional[str],
    ) -> tuple[bool, Optional[str], list[dict[str, Any]], Optional[dict[str, Any]]]:
        """Check budget controller and fetch eligible Gemini projects in one short DB session."""

        if getattr(self, "_explicit_gemini_disabled", False):
            return False, "Injected GeminiProvider is not configured.", [], None

        ctx_now = _telemetry_ctx.get()
        if ctx_now.get("gemini_cap_reached"):
            return False, "Per-generation Gemini call limit reached; using fallback provider.", [], None

        async def _query():
            async with AsyncSessionLocal() as db:
                cfg = await self._budget.get_or_create_config(db)
                allowed, reason, _ = await self._budget.check_gemini_allowed(
                    db,
                    user_id=user_id,
                    generation_gemini_calls=gen_calls,
                    task_type=task_type,
                    agent_name=agent_name,
                )
                if not allowed:
                    if reason and "per-generation" in reason.lower():
                        updated = dict(ctx_now)
                        updated["gemini_cap_reached"] = True
                        _telemetry_ctx.set(updated)
                    await db.commit()
                    return False, reason, [], None
                candidates = await self._key_manager.get_eligible_project_candidates(
                    db, load_balance=cfg.load_balance_projects
                )
                pricing = cfg.model_pricing_usd_per_1m
                is_free = cfg.is_free_tier
                await db.commit()
                return True, None, candidates, {"pricing": pricing, "is_free_tier": is_free}

        try:
            return await asyncio.wait_for(_query(), timeout=2.0)
        except Exception:
            # Test / no-DB fallback: use env GeminiProvider if configured
            if self._gemini.is_configured:
                return (
                    True,
                    None,
                    [
                        {
                            "project_id": None,
                            "project_identifier": "env-default",
                            "key_id": None,
                            "api_key": None,
                            "model": settings.GEMINI_MODEL,
                        }
                    ],
                    {"pricing": None, "is_free_tier": True},
                )
            return False, "No Gemini project configured.", [], None

    async def _record_gemini_outcome(
        self,
        success: bool,
        project_id: Optional[uuid.UUID],
        project_identifier: str,
        key_id: Optional[uuid.UUID],
        tokens_used: Optional[int] = None,
        exc: Optional[Exception] = None,
        raw_key: Optional[str] = None,
        task_type: Optional[str] = None,
        agent_name: Optional[str] = None,
    ) -> None:
        async def _write():
            async with AsyncSessionLocal() as db:
                if success:
                    await self._key_manager.record_project_success(
                        db, project_id, project_identifier, key_id, tokens_used=tokens_used
                    )
                elif exc is not None:
                    await self._key_manager.record_project_failure(
                        db,
                        project_id,
                        project_identifier,
                        key_id,
                        exc,
                        raw_key=raw_key,
                        task_type=task_type,
                        agent_name=agent_name,
                    )
                await db.commit()

        try:
            await asyncio.wait_for(_write(), timeout=1.5)
        except Exception:
            pass

    async def _log_failover(
        self,
        event_type: str,
        source_provider: str,
        target_provider: str,
        reason: str,
        source_project: Optional[str] = None,
        target_project: Optional[str] = None,
        task_type: Optional[str] = None,
        agent_name: Optional[str] = None,
        error_category: Optional[str] = None,
    ) -> None:
        async def _write():
            async with AsyncSessionLocal() as db:
                db.add(
                    AiFailoverEvent(
                        event_type=event_type,
                        source_provider=source_provider,
                        source_project_identifier=source_project,
                        target_provider=target_provider,
                        target_project_identifier=target_project,
                        task_type=task_type,
                        agent_name=agent_name,
                        error_category=error_category,
                        reason=reason[:500],
                    )
                )
                await db.commit()

        try:
            await asyncio.wait_for(_write(), timeout=1.5)
        except Exception:
            pass

    async def _invoke_gemini_with_failover(
        self,
        prompt: str,
        operation: str,
        task_type: str,
        agent_name: Optional[str],
        system_instruction: Optional[str],
        json_mode: bool,
        pydantic_model: Optional[Type[BaseModel]],
        timeout_seconds: float,
        tools: Optional[list[Callable[..., Any]]],
        model_override: Optional[str],
        user_id: Optional[uuid.UUID],
        project_id: Optional[uuid.UUID],
        fallback_used: bool,
    ) -> tuple[Any, dict[str, Any]]:
        ctx = _telemetry_ctx.get()
        gen_calls = int(ctx.get("generation_gemini_calls", 0))
        allowed, block_reason, candidates, budget_info = await self._get_gemini_candidates_and_budget(
            user_id=user_id,
            gen_calls=gen_calls,
            task_type=task_type,
            agent_name=agent_name,
        )
        if not allowed:
            raise GeminiQuotaExhaustedError(block_reason or "Gemini budget limit reached.")
        if not candidates:
            raise RuntimeError("No eligible Gemini projects or keys available.")

        errors: list[str] = []
        for idx, cand in enumerate(candidates):
            g_proj_id = cand.get("project_id")
            g_proj_ident = str(cand.get("project_identifier") or "env-default")
            g_key_id = cand.get("key_id")
            raw_key = cand.get("api_key")
            model_name = _normalize_gemini_model(model_override or cand.get("model") or settings.GEMINI_MODEL)
            t0 = time.perf_counter()
            idem_key = str(uuid.uuid4())
            effective_prompt = prompt

            for attempt in range(1, self.MAX_RETRIES + 1):
                try:
                    usage_res = await self._gemini.generate_with_usage(
                        prompt=effective_prompt,
                        model_name=model_name,
                        system_instruction=system_instruction,
                        json_mode=json_mode,
                        tools=tools,
                        timeout_seconds=timeout_seconds,
                        api_key_override=raw_key,
                    )
                    raw_text = usage_res["text"]
                    result: Any = raw_text
                    if json_mode:
                        parsed = _parse_json_lenient(raw_text)
                        result = pydantic_model.model_validate(parsed) if pydantic_model is not None else parsed

                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    p_tok = usage_res["prompt_tokens"]
                    c_tok = usage_res["completion_tokens"]
                    th_tok = usage_res["thinking_tokens"]
                    ca_tok = usage_res["cached_tokens"]
                    tot_tok = usage_res["total_tokens"]
                    cost = self._budget.calculate_cost_usd(
                        model_name,
                        p_tok,
                        c_tok,
                        (budget_info or {}).get("pricing"),
                        bool((budget_info or {}).get("is_free_tier", True)),
                    )

                    await self._record_gemini_outcome(
                        success=True,
                        project_id=g_proj_id,
                        project_identifier=g_proj_ident,
                        key_id=g_key_id,
                        tokens_used=tot_tok,
                    )
                    await self._budget.increment_user_daily_gemini_calls(user_id)
                    _telemetry_ctx.set({**ctx, "generation_gemini_calls": gen_calls + 1})

                    await _record_telemetry(
                        operation=operation,
                        provider="gemini",
                        model=model_name,
                        status="success",
                        response_time_ms=elapsed_ms,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        thinking_tokens=th_tok,
                        cached_tokens=ca_tok,
                        total_tokens=tot_tok,
                        estimated_cost_usd=cost,
                        gemini_project_id=g_proj_id,
                        gemini_key_id=g_key_id,
                        agent_name=agent_name,
                        task_type=task_type,
                        fallback_used=fallback_used or (idx > 0),
                        idempotency_key=idem_key,
                        user_id=user_id,
                        project_id=project_id,
                    )
                    if idx > 0:
                        await self._log_failover(
                            event_type="project_failover",
                            source_provider="gemini",
                            target_provider="gemini",
                            source_project=str(candidates[idx - 1].get("project_identifier")),
                            target_project=g_proj_ident,
                            task_type=task_type,
                            agent_name=agent_name,
                            reason=f"Failed over to Gemini Project '{g_proj_ident}'.",
                        )

                    meta = {
                        "provider": "gemini",
                        "model": model_name,
                        "gemini_project": g_proj_ident,
                        "duration_ms": elapsed_ms,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "thinking_tokens": th_tok,
                        "cached_tokens": ca_tok,
                        "total_tokens": tot_tok,
                        "estimated_cost_usd": cost,
                        "fallback_used": fallback_used or (idx > 0),
                        "task": task_type,
                        "agent_name": agent_name,
                    }
                    return result, meta

                except (json.JSONDecodeError, ValidationError) as exc:
                    if attempt == self.MAX_RETRIES:
                        raise
                    effective_prompt = (
                        f"{prompt}\n\nYour previous response failed JSON/schema validation: {exc}. Return ONLY valid JSON."
                    )
                except Exception as exc:
                    cat, retry_after, _ = classify_gemini_error(exc)
                    is_transient = cat in ("rate_limit_rpm", "rate_limit_tpm", "provider_5xx") and attempt < self.MAX_RETRIES
                    if is_transient and (retry_after is None or retry_after <= 10.0):
                        await asyncio.sleep(min(5.0, retry_after or (1.0 * attempt)) + random.uniform(0.05, 0.35))
                        continue

                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    await self._record_gemini_outcome(
                        success=False,
                        project_id=g_proj_id,
                        project_identifier=g_proj_ident,
                        key_id=g_key_id,
                        exc=exc,
                        raw_key=raw_key,
                        task_type=task_type,
                        agent_name=agent_name,
                    )
                    await _record_telemetry(
                        operation=operation,
                        provider="gemini",
                        model=model_name,
                        status="failed",
                        response_time_ms=elapsed_ms,
                        gemini_project_id=g_proj_id,
                        gemini_key_id=g_key_id,
                        agent_name=agent_name,
                        task_type=task_type,
                        fallback_used=fallback_used or (idx > 0),
                        idempotency_key=idem_key,
                        error_category=cat,
                        error_message=str(exc),
                        user_id=user_id,
                        project_id=project_id,
                    )
                    errors.append(f"{g_proj_ident} ({cat}): {_scrub_error(str(exc))}")
                    break

        raise GeminiQuotaExhaustedError("All eligible Gemini projects failed: " + " | ".join(errors))

    async def _invoke_single_provider(
        self,
        provider_name: str,
        model_name: str,
        prompt: str,
        operation: str,
        task_type: str,
        agent_name: Optional[str],
        system_instruction: Optional[str],
        json_mode: bool,
        pydantic_model: Optional[Type[BaseModel]],
        timeout_seconds: float,
        tools: Optional[list[Callable[..., Any]]],
        user_id: Optional[uuid.UUID],
        project_id: Optional[uuid.UUID],
        fallback_used: bool,
    ) -> tuple[Any, dict[str, Any]]:
        if provider_name == "gemini":
            return await self._invoke_gemini_with_failover(
                prompt=prompt,
                operation=operation,
                task_type=task_type,
                agent_name=agent_name,
                system_instruction=system_instruction,
                json_mode=json_mode,
                pydantic_model=pydantic_model,
                timeout_seconds=timeout_seconds,
                tools=tools,
                model_override=model_name if model_name != settings.GEMINI_MODEL else None,
                user_id=user_id,
                project_id=project_id,
                fallback_used=fallback_used,
            )

        provider = self._injected_provider if provider_name == "injected" else self._ollama
        effective_prompt = prompt
        last_error: Optional[Exception] = None
        prompt_tokens: Optional[int] = None
        completion_tokens: Optional[int] = None
        t0 = time.perf_counter()
        idem_key = str(uuid.uuid4())

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                raw_text, p_tok, c_tok = await provider.generate_content(
                    prompt=effective_prompt,
                    model_name=model_name,
                    system_instruction=system_instruction,
                    json_mode=json_mode,
                    tools=tools if provider_name != "ollama" else None,
                    timeout_seconds=timeout_seconds,
                )
                prompt_tokens = p_tok or prompt_tokens
                completion_tokens = c_tok or completion_tokens

                result: Any = raw_text
                if json_mode:
                    parsed = _parse_json_lenient(raw_text)
                    result = pydantic_model.model_validate(parsed) if pydantic_model is not None else parsed

                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                total_tok = (
                    (prompt_tokens or 0) + (completion_tokens or 0)
                    if (prompt_tokens is not None or completion_tokens is not None)
                    else None
                )
                prov_label = "custom" if provider_name == "injected" else provider_name
                await _record_telemetry(
                    operation=operation,
                    provider=prov_label,
                    model=model_name,
                    status="success",
                    response_time_ms=elapsed_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tok,
                    estimated_cost_usd=0.0 if prov_label == "ollama" else None,
                    agent_name=agent_name,
                    task_type=task_type,
                    fallback_used=fallback_used,
                    idempotency_key=idem_key,
                    user_id=user_id,
                    project_id=project_id,
                )
                meta = {
                    "provider": prov_label,
                    "model": model_name,
                    "duration_ms": elapsed_ms,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tok,
                    "fallback_used": fallback_used,
                    "task": task_type,
                    "agent_name": agent_name,
                }
                return result, meta

            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                effective_prompt = (
                    f"{prompt}\n\nYour previous response failed JSON/schema validation: {exc}. Return ONLY valid JSON."
                )
            except asyncio.TimeoutError as exc:
                last_error = exc
            except OllamaError as exc:
                last_error = exc
                if exc.category in ("connection_error", "model_not_found", "validation_error", "resource_exhausted"):
                    break
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                daily_exhausted = _is_daily_quota_exhausted(err_str)
                is_transient = (not daily_exhausted) and (
                    "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "503" in err_str or "UNAVAILABLE" in err_str
                )
                if daily_exhausted or attempt == self.MAX_RETRIES or not is_transient:
                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    cat = "quota_exhausted" if daily_exhausted else _classify_error(exc)
                    await _record_telemetry(
                        operation=operation,
                        provider="custom" if provider_name == "injected" else provider_name,
                        model=model_name,
                        status="failed",
                        response_time_ms=elapsed_ms,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        agent_name=agent_name,
                        task_type=task_type,
                        fallback_used=fallback_used,
                        idempotency_key=idem_key,
                        error_category=cat,
                        error_message=err_str,
                        user_id=user_id,
                        project_id=project_id,
                    )
                    if daily_exhausted:
                        raise GeminiQuotaExhaustedError("Gemini API daily quota is exhausted.") from exc
                    raise
                retry_after = _parse_retry_delay_seconds(err_str)
                backoff = min(15.0, retry_after) if retry_after is not None else min(10.0, 1.0 * (2 ** (attempt - 1)))
                await asyncio.sleep(backoff + random.uniform(0.05, 0.45))
                continue

            if attempt < self.MAX_RETRIES:
                await asyncio.sleep(0.4 * attempt)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        await _record_telemetry(
            operation=operation,
            provider="custom" if provider_name == "injected" else provider_name,
            model=model_name,
            status="failed",
            response_time_ms=elapsed_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            agent_name=agent_name,
            task_type=task_type,
            fallback_used=fallback_used,
            idempotency_key=idem_key,
            error_category=_classify_error(last_error) if last_error else "provider_error",
            error_message=str(last_error),
            user_id=user_id,
            project_id=project_id,
        )
        raise RuntimeError(f"{provider_name} failed: {_scrub_error(str(last_error))}") from last_error

    async def generate_json(
        self,
        prompt: str,
        task: Optional[str] = None,
        expected_schema: Optional[dict] = None,
        pydantic_model: Optional[Type[BaseModel]] = None,
        operation: Optional[str] = None,
        system_instruction: Optional[str] = None,
        preferred_provider: Optional[str] = None,
        model_override: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        tools: Optional[list[Callable[..., Any]]] = None,
        agent_name: Optional[str] = None,
        use_cache: bool = True,
    ) -> Any:
        """Route a structured JSON generation request through the unified provider chain."""
        ctx = _telemetry_ctx.get()
        op_name = operation or ctx.get("operation") or "ai_call"
        resolved_agent = agent_name or ctx.get("agent_name") or OPERATION_TO_AGENT.get(op_name)
        resolved_task = task or OPERATION_TO_TASK.get(op_name, "general")
        user_id = ctx.get("user_id")
        project_id = ctx.get("project_id")

        effective_prompt = prompt
        if expected_schema and "schema" not in prompt.lower():
            effective_prompt = f"{prompt}\n\nExpected JSON schema:\n{json.dumps(expected_schema)}"

        ckey = self._cache_key(user_id, project_id, f"json:{resolved_task}", effective_prompt) if use_cache else None
        if ckey and ckey in _SEMANTIC_CACHE:
            ts, cached_val, cached_meta = _SEMANTIC_CACHE[ckey]
            if time.time() - ts <= _SEMANTIC_CACHE_TTL_SEC:
                self.last_meta = {**cached_meta, "cached": True}
                return cached_val

        config = await self.get_runtime_config()
        candidates = self._resolve_provider_order(
            config, task=resolved_task, operation=op_name, preferred_provider=preferred_provider
        )
        if not candidates:
            raise AIProviderUnavailableError("No AI provider is enabled or configured.")

        errors: list[str] = []
        for idx, pname in enumerate(candidates):
            p_timeout = self._resolve_provider_timeout(pname, resolved_task, config, timeout_seconds)
            model_name = self._get_model_for_provider(pname, config, model_override if idx == 0 else None)
            try:
                result, meta = await self._invoke_single_provider(
                    provider_name=pname,
                    model_name=model_name,
                    prompt=effective_prompt,
                    operation=op_name,
                    task_type=resolved_task,
                    agent_name=resolved_agent,
                    system_instruction=system_instruction,
                    json_mode=True,
                    pydantic_model=pydantic_model,
                    timeout_seconds=p_timeout,
                    tools=tools,
                    user_id=user_id,
                    project_id=project_id,
                    fallback_used=idx > 0,
                )
                self.last_meta = meta
                if ckey:
                    _SEMANTIC_CACHE[ckey] = (time.time(), result, meta)
                if idx > 0:
                    await self._log_failover(
                        event_type="provider_failover",
                        source_provider=candidates[idx - 1],
                        target_provider=pname,
                        task_type=resolved_task,
                        agent_name=resolved_agent,
                        reason=f"Provider '{candidates[idx - 1]}' failed; continued with '{pname}'.",
                    )
                return result
            except asyncio.CancelledError:
                raise
            except GeminiQuotaExhaustedError as exc:
                if self._injected_provider is not None:
                    raise
                errors.append(f"{pname}: {_scrub_error(str(exc))}")
            except Exception as exc:
                errors.append(f"{pname}: {_scrub_error(str(exc))}")

        raise AIProviderUnavailableError("All configured AI providers failed: " + " | ".join(errors))

    async def generate_text(
        self,
        prompt: str,
        task: Optional[str] = None,
        operation: Optional[str] = None,
        system_instruction: Optional[str] = None,
        preferred_provider: Optional[str] = None,
        model_override: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        tools: Optional[list[Callable[..., Any]]] = None,
        agent_name: Optional[str] = None,
    ) -> str:
        """Route a plain-text generation request through the unified provider chain."""
        ctx = _telemetry_ctx.get()
        op_name = operation or ctx.get("operation") or "ai_call"
        resolved_agent = agent_name or ctx.get("agent_name") or OPERATION_TO_AGENT.get(op_name)
        resolved_task = task or OPERATION_TO_TASK.get(op_name, "general")
        user_id = ctx.get("user_id")
        project_id = ctx.get("project_id")

        config = await self.get_runtime_config()
        candidates = self._resolve_provider_order(
            config, task=resolved_task, operation=op_name, preferred_provider=preferred_provider
        )
        if not candidates:
            raise AIProviderUnavailableError("No AI provider is enabled or configured.")

        errors: list[str] = []
        for idx, pname in enumerate(candidates):
            p_timeout = self._resolve_provider_timeout(pname, resolved_task, config, timeout_seconds)
            model_name = self._get_model_for_provider(pname, config, model_override if idx == 0 else None)
            try:
                result, meta = await self._invoke_single_provider(
                    provider_name=pname,
                    model_name=model_name,
                    prompt=prompt,
                    operation=op_name,
                    task_type=resolved_task,
                    agent_name=resolved_agent,
                    system_instruction=system_instruction,
                    json_mode=False,
                    pydantic_model=None,
                    timeout_seconds=p_timeout,
                    tools=tools,
                    user_id=user_id,
                    project_id=project_id,
                    fallback_used=idx > 0,
                )
                self.last_meta = meta
                return str(result)
            except asyncio.CancelledError:
                raise
            except GeminiQuotaExhaustedError as exc:
                if self._injected_provider is not None:
                    raise
                errors.append(f"{pname}: {_scrub_error(str(exc))}")
            except Exception as exc:
                errors.append(f"{pname}: {_scrub_error(str(exc))}")

        raise AIProviderUnavailableError("All configured AI providers failed: " + " | ".join(errors))

    async def stream_text(
        self,
        prompt: str,
        task: Optional[str] = None,
        operation: Optional[str] = None,
        system_instruction: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> AsyncIterator[str]:
        op_name = operation or "ai_stream"
        config = await self.get_runtime_config()
        candidates = self._resolve_provider_order(config, task=task, operation=op_name)
        if candidates and candidates[0] == "ollama":
            model_name = self._get_model_for_provider("ollama", config, None)
            async for chunk in self._ollama.stream_content(
                prompt=prompt,
                model_name=model_name,
                system_instruction=system_instruction,
                timeout_seconds=timeout_seconds,
            ):
                yield chunk
            return
        full = await self.generate_text(
            prompt=prompt,
            task=task,
            operation=op_name,
            system_instruction=system_instruction,
            timeout_seconds=timeout_seconds,
        )
        if full:
            yield full

    # --- Backward-compatible aliases ---

    async def call_gemini(
        self,
        prompt: str,
        expected_schema: Optional[dict] = None,
        pydantic_model: Optional[Type[BaseModel]] = None,
        operation: Optional[str] = None,
        system_instruction: Optional[str] = None,
        model_override: Optional[str] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        tools: Optional[list[Callable[..., Any]]] = None,
    ) -> Any:
        return await self.generate_json(
            prompt=prompt,
            expected_schema=expected_schema,
            pydantic_model=pydantic_model,
            operation=operation,
            system_instruction=system_instruction,
            model_override=model_override,
            timeout_seconds=timeout_seconds,
            tools=tools,
        )

    async def call_text(
        self,
        prompt: str,
        operation: Optional[str] = None,
        system_instruction: Optional[str] = None,
        model_override: Optional[str] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        tools: Optional[list[Callable[..., Any]]] = None,
    ) -> str:
        return await self.generate_text(
            prompt=prompt,
            operation=operation,
            system_instruction=system_instruction,
            model_override=model_override,
            timeout_seconds=timeout_seconds,
            tools=tools,
        )
