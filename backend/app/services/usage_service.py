"""
Atomic Daily Usage Allowance Service (Asia/Kolkata midnight reset).
- Default: 1 new website generation per day per user.
- Editing existing websites NEVER consumes the new website generation allowance.
- Separate configurable AI editing usage limit.
- Uses PostgreSQL row-level locking (SELECT ... FOR UPDATE) to prevent race-condition bypasses.
"""

import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import SystemSetting
from app.models.agentic import DailyUsageRecord

try:
    IST_TZ = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST_TZ = timezone(timedelta(hours=5, minutes=30))


def current_ist_date():
    return datetime.now(IST_TZ).date()


def next_ist_midnight_iso() -> str:
    now_ist = datetime.now(IST_TZ)
    tomorrow = (now_ist + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return tomorrow.isoformat()


class UsageLimitService:
    """Enforces atomic daily website generation & AI editing limits."""

    async def get_limits(self, db: AsyncSession) -> tuple[int, int]:
        res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
        setting = res.scalar_one_or_none()
        gen_limit = setting.daily_generation_limit if setting else 1
        edit_limit = setting.daily_edit_limit if setting else 50
        return max(1, gen_limit), max(1, edit_limit)

    async def _ensure_and_lock_row(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> DailyUsageRecord:
        today = current_ist_date()
        # Atomic upsert-if-missing on PostgreSQL; fallback to select/insert for SQLite in unit tests
        dialect = db.bind.dialect.name if db.bind is not None else ""
        if dialect == "postgresql":
            stmt = (
                pg_insert(DailyUsageRecord)
                .values(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    usage_date=today,
                    generations_used=0,
                    edits_used=0,
                    updated_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_nothing(constraint="uq_daily_usage_user_date")
            )
            await db.execute(stmt)
            res = await db.execute(
                select(DailyUsageRecord)
                .where(
                    DailyUsageRecord.user_id == user_id,
                    DailyUsageRecord.usage_date == today,
                )
                .with_for_update()
            )
            return res.scalar_one()

        res = await db.execute(
            select(DailyUsageRecord).where(
                DailyUsageRecord.user_id == user_id,
                DailyUsageRecord.usage_date == today,
            )
        )
        row = res.scalar_one_or_none()
        if row is None:
            row = DailyUsageRecord(
                user_id=user_id,
                usage_date=today,
                generations_used=0,
                edits_used=0,
            )
            db.add(row)
            await db.flush()
        return row

    async def get_usage_summary(self, db: AsyncSession, user_id: uuid.UUID) -> dict:
        gen_limit, edit_limit = await self.get_limits(db)
        today = current_ist_date()
        res = await db.execute(
            select(DailyUsageRecord).where(
                DailyUsageRecord.user_id == user_id,
                DailyUsageRecord.usage_date == today,
            )
        )
        row = res.scalar_one_or_none()
        gen_used = row.generations_used if row else 0
        edit_used = row.edits_used if row else 0
        return {
            "usage_date_ist": today.isoformat(),
            "reset_at_ist": next_ist_midnight_iso(),
            "generations_used": gen_used,
            "daily_generation_limit": gen_limit,
            "generations_remaining": max(0, gen_limit - gen_used),
            "edits_used": edit_used,
            "daily_edit_limit": edit_limit,
            "edits_remaining": max(0, edit_limit - edit_used),
        }

    async def reserve_generation_slot(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        """Atomically reserve 1 generation slot. Raises HTTP 429 if daily limit reached."""
        gen_limit, _ = await self.get_limits(db)
        row = await self._ensure_and_lock_row(db, user_id)
        if row.generations_used >= gen_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily website generation limit reached ({row.generations_used}/{gen_limit}). "
                    f"Resets at 12:00 AM Asia/Kolkata ({next_ist_midnight_iso()})."
                ),
            )
        row.generations_used += 1
        row.updated_at = datetime.now(timezone.utc)
        await db.flush()

    async def release_generation_slot(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        """Refund reserved generation slot if background generation failed before committing."""
        row = await self._ensure_and_lock_row(db, user_id)
        if row.generations_used > 0:
            row.generations_used -= 1
            row.updated_at = datetime.now(timezone.utc)
            await db.flush()

    async def consume_edit_slot(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        """Atomically consume 1 AI edit slot (does NOT touch generations_used)."""
        _, edit_limit = await self.get_limits(db)
        row = await self._ensure_and_lock_row(db, user_id)
        if row.edits_used >= edit_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily AI editing limit reached ({row.edits_used}/{edit_limit}). "
                    f"Resets at 12:00 AM Asia/Kolkata."
                ),
            )
        row.edits_used += 1
        row.updated_at = datetime.now(timezone.utc)
        await db.flush()
