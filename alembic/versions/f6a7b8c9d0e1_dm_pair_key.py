"""Add dm_pair_key for idempotent DM conversations

Revision ID: f6a7b8c9d0e1_dm_pair_key
Revises: e5f6a7b8c9d0_channel_categories
Create Date: 2026-11-30 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6a7b8c9d0e1_dm_pair_key'
down_revision: Union[str, Sequence[str], None] = 'e5f6a7b8c9d0_channel_categories'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Adicionar coluna dm_pair_key para conversas privadas (DMs)
    op.add_column(
        "conversations",
        sa.Column("dm_pair_key", sa.String(length=64), nullable=True),
    )

    # Índice único parcial: impede criar duas DMs com o mesmo par de usuários
    op.create_index(
        "uq_conversations_dm_pair_key",
        "conversations",
        ["dm_pair_key"],
        unique=True,
        postgresql_where=sa.text("group_id IS NULL AND dm_pair_key IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_conversations_dm_pair_key",
        table_name="conversations",
        postgresql_where=sa.text("group_id IS NULL AND dm_pair_key IS NOT NULL"),
    )
    op.drop_column("conversations", "dm_pair_key")
