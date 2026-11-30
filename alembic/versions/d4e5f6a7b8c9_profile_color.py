"""add profile_color to users table

Revision ID: d4e5f6a7b8c9_profile_color
Revises: c3d4e5f6a7b8_profile_frame_id
Create Date: 2026-11-30 07:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9_profile_color'
down_revision: Union[str, Sequence[str], None] = 'c3d4e5f6a7b8_profile_frame_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("profile_color", sa.String(length=7), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "profile_color")
