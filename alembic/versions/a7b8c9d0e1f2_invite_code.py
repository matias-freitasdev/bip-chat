"""Add invite_code to groups

Revision ID: a7b8c9d0e1f2_invite_code
Revises: f6a7b8c9d0e1_dm_pair_key
Create Date: 2026-12-01 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision: str = 'a7b8c9d0e1f2_invite_code'
down_revision: Union[str, Sequence[str], None] = 'f6a7b8c9d0e1_dm_pair_key'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "groups",
        sa.Column("invite_code", sa.String(length=20), nullable=True, unique=True, index=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("groups", "invite_code")
