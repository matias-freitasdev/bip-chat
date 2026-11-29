from datetime import UTC, datetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Friendship(SQLModel, table=True):
    __tablename__ = "friendships"

    id: int | None = Field(default=None, primary_key=True)
    user_low_id: int = Field(foreign_key="users.id")
    user_high_id: int = Field(foreign_key="users.id")
    requester_id: int = Field(foreign_key="users.id")
    addressee_id: int = Field(foreign_key="users.id")
    status: str = Field(default="pending", max_length=20)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("user_low_id", "user_high_id", name="uq_friendship_pair"),
    )
