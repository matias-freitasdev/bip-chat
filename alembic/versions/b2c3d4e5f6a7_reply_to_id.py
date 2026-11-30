"""add reply_to_id to messages table

Revision ID: b2c3d4e5f6a7_reply_to_id
Revises: a1b2c3d4e5f6_add_channels_table
Create Date: 2026-11-30 04:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7_reply_to_id'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6_add_channels_table'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("messages") as batch_op:
        batch_op.add_column(sa.Column("reply_to_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_messages_reply_to_id",
            "messages",
            ["reply_to_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_constraint("fk_messages_reply_to_id", type_="foreignkey")
        batch_op.drop_column("reply_to_id")
