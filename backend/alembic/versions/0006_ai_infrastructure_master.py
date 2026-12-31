"""ai infrastructure master upgrade (gemini key manager, budget controller, failover)

Revision ID: 0006_ai_infrastructure_master
Revises: 0005_ai_provider_routing
Create Date: 2026-11-29 17:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_ai_infrastructure_master"
down_revision: Union[str, None] = "0005_ai_provider_routing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gemini_projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("project_identifier", sa.String(length=120), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("health_status", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("preferred_model", sa.String(length=100), nullable=False, server_default="gemini-1.5-flash"),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_category", sa.String(length=60), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("observed_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("observed_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_gemini_projects_project_identifier", "gemini_projects", ["project_identifier"], unique=True)
    op.create_index("ix_gemini_projects_priority", "gemini_projects", ["priority"])
    op.create_index("ix_gemini_projects_is_enabled", "gemini_projects", ["is_enabled"])
    op.create_index("ix_gemini_projects_health_status", "gemini_projects", ["health_status"])

    op.create_table(
        "gemini_api_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("gemini_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("encrypted_key", sa.Text(), nullable=False),
        sa.Column("key_version", sa.String(length=20), nullable=False, server_default="v1"),
        sa.Column("masked_key", sa.String(length=40), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("preferred_model", sa.String(length=100), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_category", sa.String(length=60), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("total_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_gemini_api_keys_project_id", "gemini_api_keys", ["project_id"])
    op.create_index("ix_gemini_api_keys_priority", "gemini_api_keys", ["priority"])
    op.create_index("ix_gemini_api_keys_is_enabled", "gemini_api_keys", ["is_enabled"])

    op.create_table(
        "ai_budget_configs",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("daily_token_target", sa.Integer(), nullable=False, server_default="250000"),
        sa.Column("monthly_token_target", sa.Integer(), nullable=False, server_default="5000000"),
        sa.Column("daily_monetary_budget_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("monthly_monetary_budget_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_free_tier", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("normal_threshold_pct", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("warning_threshold_pct", sa.Integer(), nullable=False, server_default="75"),
        sa.Column("critical_threshold_pct", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("hard_limit_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("emergency_disable_gemini", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("max_gemini_calls_per_generation", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("max_gemini_calls_per_user_daily", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("load_balance_projects", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("per_agent_token_targets", sa.JSON(), nullable=True),
        sa.Column("model_pricing_usd_per_1m", sa.JSON(), nullable=True),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ai_failover_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("source_provider", sa.String(length=40), nullable=True),
        sa.Column("source_project_identifier", sa.String(length=120), nullable=True),
        sa.Column("target_provider", sa.String(length=40), nullable=True),
        sa.Column("target_project_identifier", sa.String(length=120), nullable=True),
        sa.Column("task_type", sa.String(length=80), nullable=True),
        sa.Column("agent_name", sa.String(length=60), nullable=True),
        sa.Column("error_category", sa.String(length=60), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_failover_events_event_type", "ai_failover_events", ["event_type"])
    op.create_index("ix_ai_failover_events_created_at", "ai_failover_events", ["created_at"])

    # Extend existing api_telemetry_logs non-destructively
    op.add_column("api_telemetry_logs", sa.Column("thinking_tokens", sa.Integer(), nullable=True))
    op.add_column("api_telemetry_logs", sa.Column("cached_tokens", sa.Integer(), nullable=True))
    op.add_column("api_telemetry_logs", sa.Column("total_tokens", sa.Integer(), nullable=True))
    op.add_column("api_telemetry_logs", sa.Column("estimated_cost_usd", sa.Float(), nullable=True))
    op.add_column(
        "api_telemetry_logs",
        sa.Column(
            "gemini_project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("gemini_projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "api_telemetry_logs",
        sa.Column(
            "gemini_key_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("gemini_api_keys.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("api_telemetry_logs", sa.Column("agent_name", sa.String(length=60), nullable=True))
    op.add_column("api_telemetry_logs", sa.Column("task_type", sa.String(length=80), nullable=True))
    op.add_column(
        "api_telemetry_logs",
        sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("api_telemetry_logs", sa.Column("idempotency_key", sa.String(length=100), nullable=True))
    op.create_index("ix_api_telemetry_logs_gemini_project_id", "api_telemetry_logs", ["gemini_project_id"])
    op.create_index("ix_api_telemetry_logs_gemini_key_id", "api_telemetry_logs", ["gemini_key_id"])
    op.create_index("ix_api_telemetry_logs_agent_name", "api_telemetry_logs", ["agent_name"])
    op.create_index("ix_api_telemetry_logs_task_type", "api_telemetry_logs", ["task_type"])
    op.create_index("ix_api_telemetry_logs_idempotency_key", "api_telemetry_logs", ["idempotency_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_api_telemetry_logs_idempotency_key", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_task_type", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_agent_name", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_gemini_key_id", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_gemini_project_id", table_name="api_telemetry_logs")
    for col in (
        "idempotency_key",
        "fallback_used",
        "task_type",
        "agent_name",
        "gemini_key_id",
        "gemini_project_id",
        "estimated_cost_usd",
        "total_tokens",
        "cached_tokens",
        "thinking_tokens",
    ):
        op.drop_column("api_telemetry_logs", col)

    op.drop_index("ix_ai_failover_events_created_at", table_name="ai_failover_events")
    op.drop_index("ix_ai_failover_events_event_type", table_name="ai_failover_events")
    op.drop_table("ai_failover_events")
    op.drop_table("ai_budget_configs")
    op.drop_index("ix_gemini_api_keys_is_enabled", table_name="gemini_api_keys")
    op.drop_index("ix_gemini_api_keys_priority", table_name="gemini_api_keys")
    op.drop_index("ix_gemini_api_keys_project_id", table_name="gemini_api_keys")
    op.drop_table("gemini_api_keys")
    op.drop_index("ix_gemini_projects_health_status", table_name="gemini_projects")
    op.drop_index("ix_gemini_projects_is_enabled", table_name="gemini_projects")
    op.drop_index("ix_gemini_projects_priority", table_name="gemini_projects")
    op.drop_index("ix_gemini_projects_project_identifier", table_name="gemini_projects")
    op.drop_table("gemini_projects")
