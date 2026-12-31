"""admin control panel and extended auth/telemetry/themes

Revision ID: 0002_admin_control_panel
Revises: 0001_initial_schema
Create Date: 2026-11-25 22:28:00.000000

"""
from datetime import datetime, timezone
import json
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_admin_control_panel"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend existing users and projects tables non-destructively
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=20), nullable=False, server_default="USER"),
    )
    op.add_column(
        "users",
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "users",
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("preferences", sa.JSON(), nullable=True),
    )

    op.add_column(
        "projects",
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # 2. Create new admin, reset-token, telemetry, theme, settings, and support tables
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)

    op.create_table(
        "api_telemetry_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("operation", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_time_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_api_telemetry_logs_user_id", "api_telemetry_logs", ["user_id"])
    op.create_index("ix_api_telemetry_logs_project_id", "api_telemetry_logs", ["project_id"])
    op.create_index("ix_api_telemetry_logs_operation", "api_telemetry_logs", ["operation"])
    op.create_index("ix_api_telemetry_logs_status", "api_telemetry_logs", ["status"])
    op.create_index("ix_api_telemetry_logs_created_at", "api_telemetry_logs", ["created_at"])

    op.create_table(
        "themes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("palette", sa.JSON(), nullable=False),
        sa.Column("fonts", sa.JSON(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_themes_name", "themes", ["name"], unique=True)

    op.create_table(
        "system_settings",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("app_name", sa.String(length=120), nullable=False, server_default="WebsiteForge"),
        sa.Column("maintenance_mode", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("registration_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("ai_model", sa.String(length=100), nullable=False, server_default="gemini-1.5-flash"),
        sa.Column("api_rate_limit_per_hour", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("max_projects_per_user", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("max_upload_mb", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("default_theme_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("default_typography", sa.JSON(), nullable=True),
        sa.Column("ai_alert_threshold_pct", sa.Integer(), nullable=False, server_default="15"),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "admin_activity_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("admin_email", sa.String(length=255), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", sa.String(length=255), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="success"),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admin_activity_logs_admin_id", "admin_activity_logs", ["admin_id"])
    op.create_index("ix_admin_activity_logs_action", "admin_activity_logs", ["action"])
    op.create_index("ix_admin_activity_logs_status", "admin_activity_logs", ["status"])
    op.create_index("ix_admin_activity_logs_created_at", "admin_activity_logs", ["created_at"])

    op.create_table(
        "support_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False, server_default="general"),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="open"),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column(
            "assigned_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])
    op.create_index("ix_support_tickets_status", "support_tickets", ["status"])

    # 3. Seed 4 system theme presets + default system_settings row
    now_iso = datetime.now(timezone.utc).isoformat()
    neon_cyber_id = str(uuid.uuid4())
    midnight_ai_id = str(uuid.uuid4())
    hyper_violet_id = str(uuid.uuid4())
    matrix_emerald_id = str(uuid.uuid4())

    default_fonts_json = json.dumps({
        "heading": "Space Grotesk",
        "body": "Inter",
        "mono": "JetBrains Mono",
    })

    seed_themes = [
        (
            neon_cyber_id,
            "Neon Cyber",
            "Deep space dark canvas with electric blue, neon cyan, and purple highlights.",
            json.dumps({
                "bg_main": "#080B14",
                "bg_secondary": "#101526",
                "bg_card": "#141B2D",
                "primary": "#2979FF",
                "secondary": "#00F5FF",
                "accent": "#A855F7",
                "glow_intensity": 0.45,
            }),
            True,
        ),
        (
            midnight_ai_id,
            "Midnight AI",
            "Clean midnight blue surface with crisp cyan and cobalt accents.",
            json.dumps({
                "bg_main": "#0B1220",
                "bg_secondary": "#111C32",
                "bg_card": "#172554",
                "primary": "#2563EB",
                "secondary": "#22D3EE",
                "accent": "#38BDF8",
                "glow_intensity": 0.35,
            }),
            False,
        ),
        (
            hyper_violet_id,
            "Hyper Violet",
            "High-contrast obsidian purple canvas with magenta and electric blue accents.",
            json.dumps({
                "bg_main": "#090814",
                "bg_secondary": "#131026",
                "bg_card": "#1B1536",
                "primary": "#A855F7",
                "secondary": "#FF3CAC",
                "accent": "#2979FF",
                "glow_intensity": 0.5,
            }),
            False,
        ),
        (
            matrix_emerald_id,
            "Matrix Emerald",
            "Stealth dark emerald canvas with vibrant mint green and cyan signals.",
            json.dumps({
                "bg_main": "#07110D",
                "bg_secondary": "#0D1E17",
                "bg_card": "#122920",
                "primary": "#2979FF",
                "secondary": "#39FF88",
                "accent": "#00F5FF",
                "glow_intensity": 0.4,
            }),
            False,
        ),
    ]

    for tid, name, desc, palette_json, is_def in seed_themes:
        is_def_sql = "true" if is_def else "false"
        safe_desc = desc.replace("'", "''")
        op.execute(
            f"INSERT INTO themes (id, name, description, palette, fonts, is_default, is_system, created_by, created_at, updated_at) "
            f"VALUES ('{tid}', '{name}', '{safe_desc}', '{palette_json}'::json, '{default_fonts_json}'::json, "
            f"{is_def_sql}, true, NULL, '{now_iso}', '{now_iso}') ON CONFLICT (name) DO NOTHING"
        )

    op.execute(
        f"INSERT INTO system_settings (id, app_name, maintenance_mode, registration_enabled, ai_model, "
        f"api_rate_limit_per_hour, max_projects_per_user, max_upload_mb, default_theme_id, default_typography, "
        f"ai_alert_threshold_pct, updated_by, updated_at) "
        f"VALUES (1, 'WebsiteForge', false, true, 'gemini-1.5-flash', 100, 25, 10, "
        f"'{neon_cyber_id}', '{default_fonts_json}'::json, 15, NULL, '{now_iso}') "
        f"ON CONFLICT (id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_index("ix_support_tickets_status", table_name="support_tickets")
    op.drop_index("ix_support_tickets_user_id", table_name="support_tickets")
    op.drop_table("support_tickets")

    op.drop_index("ix_admin_activity_logs_created_at", table_name="admin_activity_logs")
    op.drop_index("ix_admin_activity_logs_status", table_name="admin_activity_logs")
    op.drop_index("ix_admin_activity_logs_action", table_name="admin_activity_logs")
    op.drop_index("ix_admin_activity_logs_admin_id", table_name="admin_activity_logs")
    op.drop_table("admin_activity_logs")

    op.drop_table("system_settings")

    op.drop_index("ix_themes_name", table_name="themes")
    op.drop_table("themes")

    op.drop_index("ix_api_telemetry_logs_created_at", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_status", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_operation", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_project_id", table_name="api_telemetry_logs")
    op.drop_index("ix_api_telemetry_logs_user_id", table_name="api_telemetry_logs")
    op.drop_table("api_telemetry_logs")

    op.drop_index("ix_password_reset_tokens_token_hash", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")

    op.drop_column("projects", "is_archived")

    op.drop_column("users", "preferences")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
    op.drop_column("users", "role")
