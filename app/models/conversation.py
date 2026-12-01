from datetime import UTC, datetime
import uuid
from sqlalchemy import ForeignKey
from sqlmodel import Field, SQLModel


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    group_id: uuid.UUID | None = Field(default=None, foreign_key="groups.id")
    dm_pair_key: str | None = Field(default=None, max_length=64)