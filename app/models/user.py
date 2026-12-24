from datetime import UTC, datetime
from pydantic import EmailStr
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str | None = Field(default=None, min_length=5, max_length=30, unique=True, index=True)
    email: EmailStr | None = Field(default=None, min_length=5, max_length=254, unique=True, index=True)
    hash_password: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Campos de perfil
    display_name: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=500)
    custom_status: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=500)
    banner_url: str | None = Field(default=None, max_length=500)
    frame_id: str | None = Field(default=None, max_length=50)
    profile_color: str | None = Field(default=None, max_length=7)

    # Versionamento de senha para invalidação de JWTs
    password_version: int = Field(default=0)

    # Administrador geral do Bip Chat
    is_admin: bool = Field(default=False)
