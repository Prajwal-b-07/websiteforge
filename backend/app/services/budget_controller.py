"""
Gemini Token Budget Controller & Cost Calculator.
- Enforces configurable daily/monthly token safety caps, monetary budgets, per-user daily Gemini caps,
  per-generation Gemini call caps, and emergency Gemini disable switch.
- Uses Redis atomic counters when configured + PostgreSQL ApiTelemetryLog aggregation.
- Never fabricates missing token counts; distinguishes actual usage from estimated costs.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.admin import ApiTelemetryLog
from app.models.ai_infrastructure import AiBudgetConfig, AiFailoverEvent
from app.services.redis_client import get_redis_client

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PRICING_USD_PER_1M: dict[str, dict[str, float]] = {
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
}


class BudgetController:
    """Enforces Gemini budgets, token targets, and per-user/per-generation caps."""

    async def get_or_create_config(self, db: AsyncSession) -> AiBudgetConfig:
        row = (await db.execute(select(AiBudgetConfig).where(AiBudgetConfig.id == 1))).scalar_one_or_none()
        if row is None:
            row = AiBudgetConfig(
                id=1,
                daily_token_target=settings.AI_BUDGET_DEFAULT_DAILY_TOKENS,
                monthly_token_target=settings.AI_BUDGET_DEFAULT_MONTHLY_TOKENS,
                daily_monetary_budget_usd=0.0,
                monthly_monetary_budget_usd=0.0,
                is_free_tier=True,
                normal_threshold_pct=50,
                warning_threshold_pct=75,
                critical_threshold_pct=90,
                hard_limit_enabled=True,
                emergency_disable_gemini=False,
                max_gemini_calls_per_generation=settings.AI_MAX_GEMINI_CALLS_PER_GEN,
                max_gemini_calls_per_user_daily=settings.AI_MAX_GEMINI_CALLS_PER_USER_DAILY,
                load_balance_projects=False,
                per_agent_token_targets={
                    "planner": 120000,
                    "builder": 60000,
                    "editor": 40000,
                    "seo_geo": 20000,
                    "tester": 10000,
                },
                model_pricing_usd_per_1m=dict(DEFAULT_MODEL_PRICING_USD_PER_1M),
            )
            db.add(row)
            await db.flush()
        return row

    @staticmethod
    def calculate_cost_usd(
        model: str,
        input_tokens: Optional[int],
        output_tokens: Optional[int],
        pricing: Optional[dict[str, dict[str, float]]],
        is_free_tier: bool,
    ) -> Optional[float]:
        """Compute cost from actual token counts; returns 0.0 on free tier, None if tokens unavailable."""
        if input_tokens is None and output_tokens is None:
            return None
        if is_free_tier:
            return 0.0
        table = pricing or DEFAULT_MODEL_PRICING_USD_PER_1M
        rates = table.get(model) or table.get("gemini-1.5-flash") or {"input": 0.075, "output": 0.30}
        in_cost = ((input_tokens or 0) / 1_000_000.0) * float(rates.get("input", 0.0))
        out_cost = ((output_tokens or 0) / 1_000_000.0) * float(rates.get("output", 0.0))
        return round(in_cost + out_cost, 6)

    async def get_usage_totals(self, db: AsyncSession) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        daily_q = await db.execute(
            select(
                func.count(ApiTelemetryLog.id),
                func.coalesce(func.sum(ApiTelemetryLog.prompt_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.completion_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.thinking_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.cached_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.total_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.estimated_cost_usd), 0.0),
            ).where(
                ApiTelemetryLog.provider == "gemini",
                ApiTelemetryLog.created_at >= day_start,
            )
        )
        d_req, d_in, d_out, d_think, d_cache, d_tot, d_cost = daily_q.one()

        monthly_q = await db.execute(
            select(
                func.count(ApiTelemetryLog.id),
                func.coalesce(func.sum(ApiTelemetryLog.total_tokens), 0),
                func.coalesce(func.sum(ApiTelemetryLog.estimated_cost_usd), 0.0),
            ).where(
                ApiTelemetryLog.provider == "gemini",
                ApiTelemetryLog.created_at >= month_start,
            )
        )
        m_req, m_tot, m_cost = monthly_q.one()

        return {
            "daily_requests": int(d_req or 0),
            "daily_input_tokens": int(d_in or 0),
            "daily_output_tokens": int(d_out or 0),
            "daily_thinking_tokens": int(d_think or 0),
            "daily_cached_tokens": int(d_cache or 0),
            "daily_total_tokens": int(d_tot or (int(d_in or 0) + int(d_out or 0))),
            "daily_cost_usd": round(float(d_cost or 0.0), 6),
            "monthly_requests": int(m_req or 0),
            "monthly_total_tokens": int(m_tot or 0),
            "monthly_cost_usd": round(float(m_cost or 0.0), 6),
        }

    def evaluate_threshold_level(self, cfg: AiBudgetConfig, totals: dict[str, Any]) -> tuple[str, float]:
        pcts: list[float] = []
        if cfg.daily_token_target > 0:
            pcts.append((totals["daily_total_tokens"] / cfg.daily_token_target) * 100.0)
        if cfg.monthly_token_target > 0:
            pcts.append((totals["monthly_total_tokens"] / cfg.monthly_token_target) * 100.0)
        if not cfg.is_free_tier and cfg.daily_monetary_budget_usd > 0:
            pcts.append((totals["daily_cost_usd"] / cfg.daily_monetary_budget_usd) * 100.0)
        if not cfg.is_free_tier and cfg.monthly_monetary_budget_usd > 0:
            pcts.append((totals["monthly_cost_usd"] / cfg.monthly_monetary_budget_usd) * 100.0)

        max_pct = round(max(pcts), 2) if pcts else 0.0
        if max_pct >= 100.0:
            return "exhausted", max_pct
        if max_pct >= cfg.critical_threshold_pct:
            return "critical", max_pct
        if max_pct >= cfg.warning_threshold_pct:
            return "warning", max_pct
        return "normal", max_pct

    async def check_gemini_allowed(
        self,
        db: AsyncSession,
        user_id: Optional[uuid.UUID] = None,
        generation_gemini_calls: int = 0,
        task_type: Optional[str] = None,
        agent_name: Optional[str] = None,
    ) -> tuple[bool, Optional[str], dict[str, Any]]:
        cfg = await self.get_or_create_config(db)
        totals = await self.get_usage_totals(db)
        level, max_pct = self.evaluate_threshold_level(cfg, totals)
        summary = {"level": level, "utilization_pct": max_pct, **totals}

        if cfg.emergency_disable_gemini:
            return False, "Gemini emergency disable switch is active.", summary

        if cfg.max_gemini_calls_per_generation > 0 and generation_gemini_calls >= cfg.max_gemini_calls_per_generation:
            return (
                False,
                f"Per-generation Gemini call cap ({cfg.max_gemini_calls_per_generation}) reached.",
                summary,
            )

        if user_id is not None and cfg.max_gemini_calls_per_user_daily > 0:
            user_calls = await self._get_user_daily_gemini_calls(db, user_id)
            if user_calls >= cfg.max_gemini_calls_per_user_daily:
                return (
                    False,
                    f"User daily Gemini call limit ({cfg.max_gemini_calls_per_user_daily}) reached.",
                    summary,
                )

        if cfg.hard_limit_enabled and level == "exhausted":
            db.add(
                AiFailoverEvent(
                    event_type="budget_blocked",
                    source_provider="gemini",
                    target_provider="ollama",
                    task_type=task_type,
                    agent_name=agent_name,
                    reason=f"Gemini hard budget reached ({max_pct:.1f}%). Routing compatible tasks to Ollama.",
                )
            )
            return False, f"Gemini hard budget limit reached ({max_pct:.1f}%).", summary

        return True, None, summary

    async def _get_user_daily_gemini_calls(self, db: AsyncSession, user_id: uuid.UUID) -> int:
        day_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        redis_client = await get_redis_client()
        if redis_client is not None:
            try:
                val = await redis_client.get(f"wf:gemini:user_daily:{user_id}:{day_str}")
                if val is not None:
                    return int(val)
            except Exception:
                pass
        day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        q = await db.execute(
            select(func.count(ApiTelemetryLog.id)).where(
                ApiTelemetryLog.user_id == user_id,
                ApiTelemetryLog.provider == "gemini",
                ApiTelemetryLog.created_at >= day_start,
            )
        )
        return int(q.scalar_one() or 0)

    async def increment_user_daily_gemini_calls(self, user_id: Optional[uuid.UUID]) -> None:
        if user_id is None:
            return
        day_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        redis_client = await get_redis_client()
        if redis_client is not None:
            try:
                key = f"wf:gemini:user_daily:{user_id}:{day_str}"
                val = await redis_client.incr(key)
                if val == 1:
                    await redis_client.expire(key, 86400)
            except Exception:
                pass
