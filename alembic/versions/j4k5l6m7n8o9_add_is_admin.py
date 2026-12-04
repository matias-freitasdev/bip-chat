"""Add is_admin field to users table

Revision ID: j4k5l6m7n8o9_add_is_admin
Revises: i3j4k5l6m7n8_member_roles
Create Date: 2026-12-04 03:00:00.000000

"""

from alembic import op
import sqlalchemy as sa


revision = "j4k5l6m7n8o9_add_is_admin"
down_revision = "i3j4k5l6m7n8_member_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    # Check if column exists
    result = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'is_admin')"
        )
    )
    if not result.scalar():
        op.add_column("users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    op.drop_column("users", "is_admin")
