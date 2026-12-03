"""Add group_roles table and role_id to group_members

Revision ID: h2i3j4k5l6m7_group_roles
Revises: g1h2i3j4k5l6_message_deletion
Create Date: 2026-12-02 18:30:00.000000

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "h2i3j4k5l6m7_group_roles"
down_revision = "g1h2i3j4k5l6_message_deletion"
branch_labels = None
depends_on = None


def _table_exists(conn, table_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = :t)"
        ),
        {"t": table_name},
    )
    return result.scalar()


def _column_exists(conn, table_name: str, column_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c)"
        ),
        {"t": table_name, "c": column_name},
    )
    return result.scalar()


def upgrade() -> None:
    conn = op.get_bind()

    # Criar tabela group_roles (idempotente — pode já existir via create_all)
    if not _table_exists(conn, "group_roles"):
        op.create_table(
            "group_roles",
            sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "group_id",
                sa.dialects.postgresql.UUID(as_uuid=True),
                sa.ForeignKey("groups.id"),
                nullable=False,
            ),
            sa.Column("name", sa.String(length=50), nullable=False),
            sa.Column("color", sa.String(length=7), nullable=False, server_default="#6E6960"),
            sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "ix_group_roles_group_id",
            "group_roles",
            ["group_id"],
        )

    # Adicionar role_id em group_members (idempotente)
    if not _column_exists(conn, "group_members", "role_id"):
        op.add_column(
            "group_members",
            sa.Column(
                "role_id",
                sa.dialects.postgresql.UUID(as_uuid=True),
                sa.ForeignKey("group_roles.id"),
                nullable=True,
            ),
        )


def downgrade() -> None:
    conn = op.get_bind()

    if _column_exists(conn, "group_members", "role_id"):
        op.drop_column("group_members", "role_id")

    if _table_exists(conn, "group_roles"):
        op.drop_index("ix_group_roles_group_id", table_name="group_roles")
        op.drop_table("group_roles")