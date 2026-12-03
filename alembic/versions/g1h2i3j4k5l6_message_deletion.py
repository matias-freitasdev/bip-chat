"""Add is_deleted and deleted_at to messages

Revision ID: g1h2i3j4k5l6_message_deletion
Revises: a7b8c9d0e1f2_invite_code
Create Date: 2026-12-01 12:45:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "g1h2i3j4k5l6_message_deletion"
down_revision = "a7b8c9d0e1f2_invite_code"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "messages",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "deleted_at")
    op.drop_column("messages", "is_deleted")
