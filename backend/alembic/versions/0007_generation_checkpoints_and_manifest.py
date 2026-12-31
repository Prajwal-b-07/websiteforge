"""add generation checkpoints, file manifest, requirements state, and completion status

Revision ID: 0007_gen_checkpoints
Revises: 0006_ai_infrastructure_master
Create Date: 2026-11-30 20:32:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_gen_checkpoints"
down_revision: Union[str, None] = "0006_ai_infrastructure_master"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("agent_executions", sa.Column("completion_status", sa.String(length=40), nullable=True))
    op.add_column("agent_executions", sa.Column("checkpoint_data", sa.JSON(), nullable=True))
    op.add_column("agent_executions", sa.Column("file_manifest", sa.JSON(), nullable=True))
    op.add_column("agent_executions", sa.Column("requirements_state", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_executions", "requirements_state")
    op.drop_column("agent_executions", "file_manifest")
    op.drop_column("agent_executions", "checkpoint_data")
    op.drop_column("agent_executions", "completion_status")
