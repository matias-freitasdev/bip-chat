"""add frame_id to users table

Revision ID: c3d4e5f6a7b8_profile_frame_id
Revises: b2c3d4e5f6a7_reply_to_id
Create Date: 2026-11-30 06:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8_profile_frame_id'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7_reply_to_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("frame_id", sa.String(length=50), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "frame_id")
