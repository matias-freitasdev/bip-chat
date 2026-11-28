from datetime import UTC, datetime
from pydantic import EmailStr
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str | None = Field(default=None, min_length=5, max_length=30, unique=True, index=True)
    email: EmailStr | None = Field(default=None, min_length=5, max_length=80, unique=True, index=True)
    hash_password: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
