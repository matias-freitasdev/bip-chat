"""Add oauth_identities table and widen users.email

Revision ID: l8m9n0p1q2r3
Revises: k7l8m9n0p1q2
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa


revision = "l8m9n0p1q2r3"
down_revision = "k7l8m9n0p1q2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    table_exists = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'oauth_identities')"
        )
    ).scalar()

    if not table_exists:
        op.create_table(
            "oauth_identities",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("provider", sa.String(length=50), nullable=False),
            sa.Column("provider_subject", sa.String(length=255), nullable=False),
            sa.Column("provider_email", sa.String(length=254), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "provider",
                "provider_subject",
                name="uq_oauth_identities_provider_subject",
            ),
            sa.UniqueConstraint(
                "user_id",
                "provider",
                name="uq_oauth_identities_user_provider",
            ),
        )
        op.create_index(
            "ix_oauth_identities_user_id",
            "oauth_identities",
            ["user_id"],
            unique=False,
        )

    email_length = conn.execute(
        sa.text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'email'"
        )
    ).scalar()
    if email_length is not None and email_length < 254:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column(
                "email",
                existing_type=sa.String(length=80),
                type_=sa.String(length=254),
                existing_nullable=True,
            )


def downgrade() -> None:
    conn = op.get_bind()
    email_length = conn.execute(
        sa.text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'email'"
        )
    ).scalar()
    if email_length is not None and email_length > 80:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column(
                "email",
                existing_type=sa.String(length=254),
                type_=sa.String(length=80),
                existing_nullable=True,
            )

    table_exists = conn.execute(
        sa.text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'oauth_identities')"
        )
    ).scalar()
    if table_exists:
        op.drop_index("ix_oauth_identities_user_id", table_name="oauth_identities")
        op.drop_table("oauth_identities")
