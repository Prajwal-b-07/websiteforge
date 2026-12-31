import uuid
from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class AgentExecution(Base):
    """Tracks a complete multi-agent orchestration run (generate, edit, optimize, test)."""

    __tablename__ = "agent_executions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )  # generate | edit | optimize | test
    status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False, index=True
    )  # pending | running | completed | failed
    current_agent: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    input_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    completion_status: Mapped[Optional[str]] = mapped_column(
        String(40), nullable=True
    )  # generation_complete | build_successful | qa_passed | partially_complete | failed
    checkpoint_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    file_manifest: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    requirements_state: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )

    steps = relationship(
        "AgentExecutionStep",
        back_populates="execution",
        cascade="all, delete-orphan",
        order_by="AgentExecutionStep.step_order.asc()",
    )


class AgentExecutionStep(Base):
    """Individual agent step within an AgentExecution."""

    __tablename__ = "agent_execution_steps"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_name: Mapped[str] = mapped_column(
        String(60), nullable=False, index=True
    )  # planner | builder | editor | seo_geo | tester
    step_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="running", nullable=False, index=True
    )  # waiting | running | completed | failed | skipped
    input_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    output_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logs: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    execution = relationship("AgentExecution", back_populates="steps")


class WebsiteMemory(Base):
    """Persistent website-specific memory used by Planning, Builder, Editing, and SEO/GEO agents."""

    __tablename__ = "website_memories"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    business_context: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    design_tokens: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    site_structure: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    editing_history_summary: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    seo_geo_history: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class AiEditMessage(Base):
    """Conversational AI website editing chat history per project."""

    __tablename__ = "ai_edit_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    target_slug: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    modified_components: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    version_created: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="applied", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )


class DailyUsageRecord(Base):
    """Tracks per-user daily website generation & AI editing counts (Asia/Kolkata date)."""

    __tablename__ = "daily_usage_records"
    __table_args__ = (
        UniqueConstraint("user_id", "usage_date", name="uq_daily_usage_user_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    generations_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    edits_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class AgentEvaluation(Base):
    """Stores automated evaluation metrics across business categories and edit instructions."""

    __tablename__ = "agent_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    code_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    responsive_ok: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    seo_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    geo_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    test_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    edit_accuracy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    api_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )
