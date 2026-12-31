"""agentic ai transformation tables and system_settings usage/agent config

Revision ID: 0003_agentic_ai_transformation
Revises: 0002_admin_control_panel
Create Date: 2026-11-28 22:54:00.000000

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_agentic_ai_transformation"
down_revision: Union[str, None] = "0002_admin_control_panel"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_AGENT_CONFIGS = json.dumps(
    {
        "planner": True,
        "builder": True,
        "editor": True,
        "seo_geo": True,
        "tester": True,
    }
)


def upgrade() -> None:
    # 1. Extend system_settings non-destructively
    op.add_column(
        "system_settings",
        sa.Column("daily_generation_limit", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "system_settings",
        sa.Column("daily_edit_limit", sa.Integer(), nullable=False, server_default="50"),
    )
    op.add_column(
        "system_settings",
        sa.Column("agent_configs", sa.JSON(), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE system_settings SET agent_configs = CAST(:cfg AS JSON) WHERE agent_configs IS NULL"
        ).bindparams(cfg=DEFAULT_AGENT_CONFIGS)
    )

    # 2. agent_executions
    op.create_table(
        "agent_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("workflow_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("current_agent", sa.String(length=60), nullable=True),
        sa.Column("input_prompt", sa.Text(), nullable=True),
        sa.Column("result_summary", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_executions_project_id", "agent_executions", ["project_id"])
    op.create_index("ix_agent_executions_user_id", "agent_executions", ["user_id"])
    op.create_index("ix_agent_executions_workflow_type", "agent_executions", ["workflow_type"])
    op.create_index("ix_agent_executions_status", "agent_executions", ["status"])
    op.create_index("ix_agent_executions_created_at", "agent_executions", ["created_at"])

    # 3. agent_execution_steps
    op.create_table(
        "agent_execution_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "execution_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agent_executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_name", sa.String(length=60), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="running"),
        sa.Column("input_summary", sa.Text(), nullable=True),
        sa.Column("output_summary", sa.Text(), nullable=True),
        sa.Column("logs", sa.JSON(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_execution_steps_execution_id", "agent_execution_steps", ["execution_id"])
    op.create_index("ix_agent_execution_steps_agent_name", "agent_execution_steps", ["agent_name"])
    op.create_index("ix_agent_execution_steps_status", "agent_execution_steps", ["status"])

    # 4. website_memories
    op.create_table(
        "website_memories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("business_context", sa.JSON(), nullable=True),
        sa.Column("design_tokens", sa.JSON(), nullable=True),
        sa.Column("site_structure", sa.JSON(), nullable=True),
        sa.Column("editing_history_summary", sa.JSON(), nullable=True),
        sa.Column("seo_geo_history", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_website_memories_project_id", "website_memories", ["project_id"], unique=True)

    # 5. ai_edit_messages
    op.create_table(
        "ai_edit_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("target_slug", sa.String(length=80), nullable=True),
        sa.Column("modified_components", sa.JSON(), nullable=True),
        sa.Column("version_created", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="applied"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_edit_messages_project_id", "ai_edit_messages", ["project_id"])
    op.create_index("ix_ai_edit_messages_created_at", "ai_edit_messages", ["created_at"])

    # 6. daily_usage_records
    op.create_table(
        "daily_usage_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("generations_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("edits_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "usage_date", name="uq_daily_usage_user_date"),
    )
    op.create_index("ix_daily_usage_records_user_id", "daily_usage_records", ["user_id"])
    op.create_index("ix_daily_usage_records_usage_date", "daily_usage_records", ["usage_date"])

    # 7. agent_evaluations
    op.create_table(
        "agent_evaluations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("code_valid", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("responsive_ok", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("seo_score", sa.Float(), nullable=True),
        sa.Column("geo_score", sa.Float(), nullable=True),
        sa.Column("test_passed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("edit_accuracy_score", sa.Float(), nullable=True),
        sa.Column("api_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_evaluations_category", "agent_evaluations", ["category"])
    op.create_index("ix_agent_evaluations_created_at", "agent_evaluations", ["created_at"])


def downgrade() -> None:
    op.drop_table("agent_evaluations")
    op.drop_table("daily_usage_records")
    op.drop_table("ai_edit_messages")
    op.drop_table("website_memories")
    op.drop_table("agent_execution_steps")
    op.drop_table("agent_executions")
    op.drop_column("system_settings", "agent_configs")
    op.drop_column("system_settings", "daily_edit_limit")
    op.drop_column("system_settings", "daily_generation_limit")
