from datetime import UTC, datetime
import uuid
from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel


class GroupInvitation(SQLModel, table=True):
    __tablename__ = "group_invitations"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="groups.id")
    inviter_id: int = Field(foreign_key="users.id")
    invitee_id: int = Field(foreign_key="users.id")
    status: str = Field(default="pending", max_length=20)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    responded_at: datetime | None = Field(default=None)

    __table_args__ = (
        UniqueConstraint(
            "group_id",
            "invitee_id",
            name="uq_group_invitation_pending",
        ),
        Index("ix_group_invitations_group_id", "group_id"),
        Index("ix_group_invitations_invitee_id", "invitee_id"),
        Index("ix_group_invitations_status", "status"),
    )
