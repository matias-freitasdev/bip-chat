from datetime import UTC, datetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class ConversationParticipant(SQLModel, table=True):
    __tablename__ = "conversation_participants"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="users.id")
    conversation_id: int | None = Field(default=None, foreign_key="conversations.id")
    joined_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("user_id", "conversation_id", name="uq_user_conversation"),
    )
