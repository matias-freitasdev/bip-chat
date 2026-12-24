from datetime import UTC, datetime

from sqlalchemy import Column, ForeignKey, Index, Integer, UniqueConstraint
from sqlmodel import Field, SQLModel


class OAuthIdentity(SQLModel, table=True):
    """Vínculo entre uma conta Bip e uma identidade de provedor OAuth.

    Não armazena tokens do provedor. O identificador estável é
    (provider, provider_subject), nunca apenas o e-mail.
    """

    __tablename__ = "oauth_identities"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    provider: str = Field(max_length=50)
    provider_subject: str = Field(max_length=255)
    provider_email: str | None = Field(default=None, max_length=254)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "provider_subject",
            name="uq_oauth_identities_provider_subject",
        ),
        UniqueConstraint(
            "user_id",
            "provider",
            name="uq_oauth_identities_user_provider",
        ),
        Index("ix_oauth_identities_user_id", "user_id"),
    )
