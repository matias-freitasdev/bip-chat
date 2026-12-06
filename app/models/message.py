from datetime import UTC, datetime
from sqlalchemy import CheckConstraint, ForeignKeyConstraint
from sqlmodel import Field, SQLModel


class Message(SQLModel, table=True):
    __tablename__ = "messages"
    id: int | None = Field(default=None, primary_key=True)
    sender_id: int | None = Field(default=None, foreign_key="users.id")
    conversation_id: int | None = Field(default=None, foreign_key="conversations.id")
    reply_to_id: int | None = Field(default=None)
    client_request_id: str | None = Field(default=None, max_length=128, unique=True, index=True)
    content: str | None = Field(default=None, max_length=5000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    is_deleted: bool = Field(default=False)
    deleted_at: datetime | None = Field(default=None)
    __table_args__ = (
        CheckConstraint(
            "length(content) > 0",
            name="ck_message_content",
        ),
        ForeignKeyConstraint(
            ["reply_to_id"],
            ["messages.id"],
            name="fk_messages_reply_to_id",
            ondelete="SET NULL",
        ),
    )
