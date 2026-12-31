"""
Database models for WebsiteForge Unified AI Infrastructure:
- GeminiProject: Google Cloud project quota pools (keys in the same project share quota)
- GeminiApiKey: Encrypted Gemini API keys (AES-256-GCM) associated with a GeminiProject
- AiBudgetConfig: Global daily/monthly token & monetary budget configuration
- AiFailoverEvent: Persistent failover, cooldown, and budget threshold events
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class GeminiProject(Base):
    """Represents a Google Cloud project quota pool for Gemini API keys."""

    __tablename__ = "gemini_projects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_identifier: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=10, nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    health_status: Mapped[str] = mapped_column(
        String(40), default="unknown", nullable=False, index=True
    )  # healthy | rate_limited | quota_exhausted | auth_error | unavailable | disabled | unknown
    preferred_model: Mapped[str] = mapped_column(String(100), default="gemini-1.5-flash", nullable=False)
    cooldown_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_health_check_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_category: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    last_error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    observed_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    keys = relationship(
        "GeminiApiKey",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="GeminiApiKey.priority.asc()",
    )


class GeminiApiKey(Base):
    """Encrypted Gemini API key record belonging to a GeminiProject quota pool."""

    __tablename__ = "gemini_api_keys"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gemini_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    encrypted_key: Mapped[str] = mapped_column(Text, nullable=False)
    key_version: Mapped[str] = mapped_column(String(20), default="v1", nullable=False)
    masked_key: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=10, nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    preferred_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_category: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    last_error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    project = relationship("GeminiProject", back_populates="keys")


class AiBudgetConfig(Base):
    """Singleton configuration for Gemini Token Budget Controller & pricing."""

    __tablename__ = "ai_budget_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    daily_token_target: Mapped[int] = mapped_column(Integer, default=250000, nullable=False)
    monthly_token_target: Mapped[int] = mapped_column(Integer, default=5000000, nullable=False)
    daily_monetary_budget_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    monthly_monetary_budget_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_free_tier: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    normal_threshold_pct: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    warning_threshold_pct: Mapped[int] = mapped_column(Integer, default=75, nullable=False)
    critical_threshold_pct: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    hard_limit_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    emergency_disable_gemini: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_gemini_calls_per_generation: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    max_gemini_calls_per_user_daily: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    load_balance_projects: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    per_agent_token_targets: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    model_pricing_usd_per_1m: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class AiFailoverEvent(Base):
    """Audit log of provider failovers, project cooldowns, recoveries, and budget triggers."""

    __tablename__ = "ai_failover_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # project_cooldown | project_failover | provider_failover | project_recovered | budget_blocked | auth_alert
    source_provider: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    source_project_identifier: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    target_provider: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    target_project_identifier: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    task_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    agent_name: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    error_category: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )
