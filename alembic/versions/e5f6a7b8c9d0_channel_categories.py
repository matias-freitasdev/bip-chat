"""add channel categories and category_id to channels

Revision ID: e5f6a7b8c9d0_channel_categories
Revises: d4e5f6a7b8c9_profile_color
Create Date: 2026-11-30 08:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5f6a7b8c9d0_channel_categories'
down_revision: Union[str, Sequence[str], None] = 'd4e5f6a7b8c9_profile_color'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "channelcategories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "name", name="uq_channelcategory_group_name"),
    )

    with op.batch_alter_table("channels") as batch_op:
        batch_op.add_column(sa.Column("category_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("order", sa.Integer(), nullable=False, server_default="0"))

    op.create_foreign_key(
        "fk_channels_category_id",
        "channels",
        "channelcategories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_channels_category_id", "channels", type_="foreignkey")
    with op.batch_alter_table("channels") as batch_op:
        batch_op.drop_column("category_id")
        batch_op.drop_column("order")

    op.drop_table("channelcategories")
