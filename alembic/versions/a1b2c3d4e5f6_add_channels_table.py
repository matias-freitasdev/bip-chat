"""add channels table and backfill default geral channel for existing groups

Revision ID: a1b2c3d4e5f6_add_channels_table
Revises: 9c0d1e2f3a4b_add_password_version
Create Date: 2026-11-29 15:48:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6_add_channels_table'
down_revision: Union[str, Sequence[str], None] = '9c0d1e2f3a4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Criar tabela channels
    op.create_table(
        "channels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("topic", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_channels_group_id",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_channels_conversation_id",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_channels_created_by",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "name", name="uq_channel_group_name"),
        sa.UniqueConstraint("conversation_id", name="uq_channel_conversation_id"),
    )
    op.create_index(
        op.f("ix_channels_group_id"),
        "channels",
        ["group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_channels_conversation_id"),
        "channels",
        ["conversation_id"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # Backfill: criar canal 'geral' para cada grupo existente
    # ------------------------------------------------------------------
    connection = op.get_bind()

    # 1. Encontrar grupos que já possuem exatamente uma Conversation
    groups_with_one_conv = connection.execute(sa.text("""
        SELECT g.id AS group_id, c.id AS conversation_id
        FROM groups g
        JOIN conversations c ON c.group_id = g.id
        WHERE g.id NOT IN (
            SELECT c2.group_id
            FROM conversations c2
            GROUP BY c2.group_id
            HAVING COUNT(*) > 1
        )
    """)).fetchall()

    for row in groups_with_one_conv:
        connection.execute(sa.text("""
            INSERT INTO channels (id, group_id, conversation_id, name, topic, created_by, created_at, is_default)
            VALUES (gen_random_uuid(), :group_id, :conversation_id, 'geral', NULL, NULL, CURRENT_TIMESTAMP, true)
        """), {
            "group_id": row.group_id,
            "conversation_id": row.conversation_id,
        })

        # Sincronizar GroupMembers com ConversationParticipants (sem duplicações)
        connection.execute(sa.text("""
            INSERT INTO conversation_participants (user_id, conversation_id, joined_at)
            SELECT gm.user_id, :conversation_id, CURRENT_TIMESTAMP
            FROM group_members gm
            WHERE gm.group_id = :group_id
            AND NOT EXISTS (
                SELECT 1 FROM conversation_participants cp
                WHERE cp.conversation_id = :conversation_id
                AND cp.user_id = gm.user_id
            )
        """), {
            "group_id": row.group_id,
            "conversation_id": row.conversation_id,
        })

    # 2. Encontrar grupos sem Conversation
    groups_without_conv = connection.execute(sa.text("""
        SELECT g.id AS group_id, g.owner_id
        FROM groups g
        LEFT JOIN conversations c ON c.group_id = g.id
        WHERE c.id IS NULL
    """)).fetchall()

    for row in groups_without_conv:
        # Criar uma nova Conversation para o grupo
        conv_result = connection.execute(sa.text("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
            RETURNING id
        """), {"group_id": row.group_id})
        conv_id = conv_result.fetchone()[0]

        # Criar ConversationParticipant para o owner
        connection.execute(sa.text("""
            INSERT INTO conversation_participants (id, user_id, conversation_id, joined_at)
            VALUES (DEFAULT, :user_id, :conversation_id, CURRENT_TIMESTAMP)
        """), {
            "user_id": row.owner_id,
            "conversation_id": conv_id,
        })

        # Criar o Channel geral
        connection.execute(sa.text("""
            INSERT INTO channels (id, group_id, conversation_id, name, topic, created_by, created_at, is_default)
            VALUES (gen_random_uuid(), :group_id, :conversation_id, 'geral', NULL, :created_by, CURRENT_TIMESTAMP, true)
        """), {
            "group_id": row.group_id,
            "conversation_id": conv_id,
            "created_by": row.owner_id,
        })

    # 3. Encontrar grupos com múltiplas Conversations -> falhar com erro claro
    groups_with_multi_conv = connection.execute(sa.text("""
        SELECT g.id AS group_id, COUNT(*) AS conv_count
        FROM groups g
        JOIN conversations c ON c.group_id = g.id
        GROUP BY g.id
        HAVING COUNT(*) > 1
    """)).fetchall()

    if groups_with_multi_conv:
        group_ids = [str(row.group_id) for row in groups_with_multi_conv]
        raise Exception(
            f"Grupos com múltiplas Conversations detectados. Não é possível determinar "
            f"qual Conversation vincular ao canal 'geral'. Grupos afetados: {', '.join(group_ids)}. "
            f"Resolva manualmente antes de executar esta migration."
        )


def downgrade() -> None:
    """Downgrade schema."""
    # Remover a tabela channels e seus índices/constraints.
    # Não apaga Conversations, Messages, Groups, GroupMembers ou dados históricos.
    op.drop_index(op.f("ix_channels_conversation_id"), table_name="channels")
    op.drop_index(op.f("ix_channels_group_id"), table_name="channels")
    op.drop_table("channels")
