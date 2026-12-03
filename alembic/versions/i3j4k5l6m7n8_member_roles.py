"""Add group_member_roles table for many-to-many member-role

Revision ID: i3j4k5l6m7n8_member_roles
Revises: h2i3j4k5l6m7_group_roles
Create Date: 2026-12-03 04:40:00.000000

"""

from alembic import op
import sqlalchemy as sa
import uuid


# revision identifiers, used by Alembic.
revision = "i3j4k5l6m7n8_member_roles"
down_revision = "h2i3j4k5l6m7_group_roles"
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

    # Criar tabela associativa group_member_roles
    if not _table_exists(conn, "group_member_roles"):
        op.create_table(
            "group_member_roles",
            sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "member_id",
                sa.dialects.postgresql.UUID(as_uuid=True),
                sa.ForeignKey("group_members.id"),
                nullable=False,
            ),
            sa.Column(
                "role_id",
                sa.dialects.postgresql.UUID(as_uuid=True),
                sa.ForeignKey("group_roles.id"),
                nullable=False,
            ),
            sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "ix_group_member_roles_member_id",
            "group_member_roles",
            ["member_id"],
        )
        op.create_index(
            "ix_group_member_roles_role_id",
            "group_member_roles",
            ["role_id"],
        )
        op.create_unique_constraint(
            "uq_member_role",
            "group_member_roles",
            ["member_id", "role_id"],
        )

    # Migrar dados: copiar role_id de group_members para group_member_roles
    if _column_exists(conn, "group_members", "role_id"):
        conn.execute(
            sa.text(
                "INSERT INTO group_member_roles (id, member_id, role_id, assigned_at) "
                "SELECT gen_random_uuid(), gm.id, gm.role_id, NOW() "
                "FROM group_members gm "
                "WHERE gm.role_id IS NOT NULL "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM group_member_roles gmr "
                "  WHERE gmr.member_id = gm.id AND gmr.role_id = gm.role_id"
                ")"
            )
        )
        # Remover coluna antiga
        op.drop_column("group_members", "role_id")


def downgrade() -> None:
    conn = op.get_bind()

    # Recriar coluna role_id em group_members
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
        # Migrar dados de volta: pegar o primeiro cargo de cada membro
        conn.execute(
            sa.text(
                "UPDATE group_members gm "
                "SET role_id = ("
                "  SELECT gmr.role_id FROM group_member_roles gmr "
                "  WHERE gmr.member_id = gm.id "
                "  ORDER BY gmr.assigned_at LIMIT 1"
                ") "
                "WHERE EXISTS ("
                "  SELECT 1 FROM group_member_roles gmr "
                "  WHERE gmr.member_id = gm.id"
                ")"
            )
        )

    # Remover tabela associativa
    if _table_exists(conn, "group_member_roles"):
        op.drop_index("ix_group_member_roles_role_id", table_name="group_member_roles")
        op.drop_index("ix_group_member_roles_member_id", table_name="group_member_roles")
        op.drop_table("group_member_roles")