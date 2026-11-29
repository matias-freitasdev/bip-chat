from datetime import UTC, datetime
from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"

    id: int | None = Field(default=None, primary_key=True)
    recipient_id: int = Field(foreign_key="users.id")
    actor_id: int | None = Field(default=None, foreign_key="users.id")
    type: str = Field(max_length=50)
    title: str = Field(max_length=200)
    content: str = Field(max_length=1000)
    event_source_id: str = Field(max_length=255)
    event_source_type: str = Field(max_length=50)
    data: str | None = Field(default=None, max_length=4000)
    read: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint(
            "recipient_id",
            "event_source_type",
            "event_source_id",
            name="uq_notification_event_source",
        ),
        Index("ix_notifications_recipient_id", "recipient_id"),
        Index("ix_notifications_recipient_id_read", "recipient_id", "read"),
        Index("ix_notifications_created_at", "created_at"),
    )
