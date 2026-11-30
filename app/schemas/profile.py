from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class ProfileRead(BaseModel):
    """Schema para leitura de perfil público (sem dados sensíveis)."""
    id: int
    username: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    custom_status: Optional[str] = None
    avatar_url: Optional[str] = None
    banner_url: Optional[str] = None
    frame_id: Optional[str] = None
    profile_color: Optional[str] = None
    created_at: Optional[str] = None
    is_friend: bool = False
    friendship_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProfileUpdate(BaseModel):
    """Schema para atualização de perfil."""
    display_name: Optional[str] = Field(default=None, max_length=50)
    bio: Optional[str] = Field(default=None, max_length=500)
    custom_status: Optional[str] = Field(default=None, max_length=100)


class PasswordChange(BaseModel):
    """Schema para alteração de senha."""
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class AvatarUploadResponse(BaseModel):
    """Resposta de upload de avatar."""
    avatar_url: str


class BannerUploadResponse(BaseModel):
    """Resposta de upload de banner."""
    banner_url: str


class ProfileColorRequest(BaseModel):
    """Requisição de atualização de cor do perfil."""
    profile_color: str | None = None


class ProfileColorResponse(BaseModel):
    """Resposta de atualização de cor do perfil."""
    profile_color: str | None
