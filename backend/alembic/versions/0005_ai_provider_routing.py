"""add multi-provider ai routing and telemetry columns

Revision ID: 0005_ai_provider_routing
Revises: 0004_shared_knowledge_base
Create Date: 2026-11-29 16:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_ai_provider_routing"
down_revision: Union[str, None] = "0004_shared_knowledge_base"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "api_telemetry_logs",
        sa.Column("provider", sa.String(length=40), nullable=False, server_default="gemini"),
    )
    op.add_column(
        "api_telemetry_logs",
        sa.Column("error_category", sa.String(length=60), nullable=True),
    )
    op.create_index("ix_api_telemetry_logs_provider", "api_telemetry_logs", ["provider"])

    op.add_column(
        "system_settings",
        sa.Column("provider_configs", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("system_settings", "provider_configs")
    op.drop_index("ix_api_telemetry_logs_provider", table_name="api_telemetry_logs")
    op.drop_column("api_telemetry_logs", "error_category")
    op.drop_column("api_telemetry_logs", "provider")
