from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, ConfigDict


class CreateUser(BaseModel):
    username: str
    email: EmailStr
    password: str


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


class UserSearchRead(BaseModel):
    """Schema leve para busca de usuários: não expõe e-mail."""
    id: int
    username: str

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
