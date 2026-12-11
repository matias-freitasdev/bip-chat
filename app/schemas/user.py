from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, ConfigDict, Field, field_validator


import re as _re

_PASSWORD_MIN_LENGTH = 8
_PASSWORD_SPECIAL_CHARS = set("!@#$%^&*()_+-=[]{}|;:,.<>?/~`")


def _validate_password_strength(password: str) -> str:
    if len(password) < _PASSWORD_MIN_LENGTH:
        raise ValueError(f"Senha deve ter pelo menos {_PASSWORD_MIN_LENGTH} caracteres")
    if not any(c.isupper() for c in password):
        raise ValueError("Senha deve conter pelo menos uma letra maiúscula")
    if not any(c.islower() for c in password):
        raise ValueError("Senha deve conter pelo menos uma letra minúscula")
    if not any(c.isdigit() for c in password):
        raise ValueError("Senha deve conter pelo menos um número")
    if not any(c in _PASSWORD_SPECIAL_CHARS for c in password):
        raise ValueError("Senha deve conter pelo menos um caractere especial")
    return password


class CreateUser(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_strength(v)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        value = v.strip()
        if not value:
            raise ValueError("Nome de usuário não pode ser vazio")
        if any(char in "<>" or ord(char) < 32 for char in value):
            raise ValueError("Nome de usuário contém caracteres inválidos")
        return value


class LoginUser(BaseModel):
    email: str
    password: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    custom_status: Optional[str] = None
    avatar_url: Optional[str] = None
    banner_url: Optional[str] = None
    frame_id: Optional[str] = None
    profile_color: Optional[str] = None
    created_at: Optional[datetime] = None
    is_admin: bool = False


class UserSearchRead(BaseModel):
    """Schema leve para busca de usuários: não expõe e-mail."""
    id: int
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PublicUserRead(BaseModel):
    """Dados públicos de usuário: nunca e-mail ou is_admin."""
    id: int
    username: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    frame_id: Optional[str] = None
    profile_color: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
