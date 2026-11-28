from datetime import UTC, datetime
from sqlalchemy import CheckConstraint
from sqlmodel import Field, SQLModel


class Message(SQLModel, table=True):
    __tablename__ = "messages"
    id: int | None = Field(default=None, primary_key=True)
    sender_id: int | None = Field(default=None, foreign_key="users.id")
    conversation_id: int | None = Field(default=None, foreign_key="conversations.id")
    content: str | None = Field(default=None, max_length=5000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    __table_args__ = (
        CheckConstraint(
            "length(content) > 0",
            name="ck_message_content",
        ),
    )
