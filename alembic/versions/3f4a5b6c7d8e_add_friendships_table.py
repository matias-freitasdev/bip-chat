"""add friendships table

Revision ID: 3f4a5b6c7d8e
Revises: 2a3b4c5d6e7f
Create Date: 2026-11-28 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite


# revision identifiers, used by Alembic.
revision: str = '3f4a5b6c7d8e'
down_revision: Union[str, Sequence[str], None] = '2a3b4c5d6e7f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Criar tabela friendships
    op.create_table(
        "friendships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_low_id", sa.Integer(), nullable=False),
        sa.Column("user_high_id", sa.Integer(), nullable=False),
        sa.Column("requester_id", sa.Integer(), nullable=False),
        sa.Column("addressee_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_low_id"], ["users.id"], ),
        sa.ForeignKeyConstraint(["user_high_id"], ["users.id"], ),
        sa.ForeignKeyConstraint(["requester_id"], ["users.id"], ),
        sa.ForeignKeyConstraint(["addressee_id"], ["users.id"], ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_low_id", "user_high_id", name="uq_friendship_pair"),
    )

    # Backfill: migrar conversas privadas existentes com exatamente 2 participantes
    # para amizades com status accepted, sem duplicar
    connection = op.get_bind()

    # Encontrar conversas com exatamente 2 participantes
    result = connection.execute(sa.text("""
        SELECT cp1.conversation_id,
               cp1.user_id AS user1_id,
               cp2.user_id AS user2_id
        FROM conversation_participants cp1
        JOIN conversation_participants cp2
          ON cp1.conversation_id = cp2.conversation_id
         AND cp1.user_id < cp2.user_id
        WHERE NOT EXISTS (
            SELECT 1 FROM conversation_participants cp3
            WHERE cp3.conversation_id = cp1.conversation_id
              AND cp3.user_id NOT IN (cp1.user_id, cp2.user_id)
        )
    """))

    rows = result.fetchall()
    for row in rows:
        conv_id, user1_id, user2_id = row
        user_low = min(user1_id, user2_id)
        user_high = max(user1_id, user2_id)

        # Verificar se já existe amizade para este par
        existing = connection.execute(sa.text("""
            SELECT id FROM friendships
            WHERE user_low_id = :low AND user_high_id = :high
        """), {"low": user_low, "high": user_high}).fetchone()

        if existing:
            continue

        # Determinar quem é o requester (usar o user1_id como requester por convenção)
        connection.execute(sa.text("""
            INSERT INTO friendships (user_low_id, user_high_id, requester_id, addressee_id, status, created_at, updated_at)
            VALUES (:low, :high, :requester, :addressee, 'accepted', :now, :now)
        """), {
            "low": user_low,
            "high": user_high,
            "requester": user1_id,
            "addressee": user2_id,
            "now": sa.text("datetime('now')"),
        })


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("friendships")
