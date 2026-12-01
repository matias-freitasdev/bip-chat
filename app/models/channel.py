from datetime import UTC, datetime
import uuid
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlmodel import Field, SQLModel


class Channel(SQLModel, table=True):
    __tablename__ = "channels"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="groups.id")
    conversation_id: int = Field(foreign_key="conversations.id", unique=True)
    name: str = Field(min_length=1, max_length=100)
    topic: str | None = Field(default=None, max_length=500)
    created_by: int | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    is_default: bool = Field(default=False)
    category_id: uuid.UUID | None = Field(default=None, foreign_key="channelcategories.id")
    order: int = Field(default=0)

    __table_args__ = (
        UniqueConstraint("group_id", "name", name="uq_channel_group_name"),
    )


class ChannelCategory(SQLModel, table=True):
    __tablename__ = "channelcategories"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="groups.id")
    name: str = Field(min_length=1, max_length=100)
    color: str | None = Field(default=None, max_length=7)
    order: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("group_id", "name", name="uq_channelcategory_group_name"),
    )
