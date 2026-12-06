"""Add client request id for idempotent message sends

Revision ID: k7l8m9n0p1q2
Revises: j4k5l6m7n8o9_add_is_admin
Create Date: 2026-12-05
"""

from alembic import op
import sqlalchemy as sa


revision = "k7l8m9n0p1q2"
down_revision = "j4k5l6m7n8o9_add_is_admin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    result = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.columns "
            "WHERE table_name = 'messages' AND column_name = 'client_request_id')"
        )
    )
    if not result.scalar():
        op.add_column(
            "messages",
            sa.Column("client_request_id", sa.String(length=128), nullable=True),
        )

    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_messages_client_request_id "
               "ON messages (client_request_id) WHERE client_request_id IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_messages_client_request_id")
    op.drop_column("messages", "client_request_id")
