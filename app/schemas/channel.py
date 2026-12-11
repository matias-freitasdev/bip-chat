from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field, ConfigDict


class ChannelBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    topic: Optional[str] = Field(default=None, max_length=500)
    is_default: bool = Field(default=False)


class ChannelCreate(ChannelBase):
    group_id: uuid.UUID
    conversation_id: int
    created_by: Optional[int] = Field(default=None)
    category_id: Optional[uuid.UUID] = Field(default=None)
    order: int = Field(default=0)


class ChannelCreateRequest(ChannelBase):
    """Schema de requisição para criação de canal via API.
    
    group_id vem da URL, conversation_id é criado pelo serviço,
    created_by vem do usuário autenticado.
    """
    category_id: Optional[uuid.UUID] = Field(default=None)


class ChannelRead(ChannelBase):
    id: uuid.UUID
    group_id: uuid.UUID
    conversation_id: int
    created_by: Optional[int] = None
    created_at: datetime
    category_id: Optional[uuid.UUID] = None
    order: int = Field(default=0)

    model_config = ConfigDict(from_attributes=True)


class ChannelUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    topic: Optional[str] = Field(default=None, max_length=500)
    category_id: Optional[uuid.UUID] = Field(default=None)


class ChannelCategoryBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    color: Optional[str] = Field(default=None, max_length=7, pattern=r"^#[0-9A-Fa-f]{6}$")


class ChannelCategoryCreate(ChannelCategoryBase):
    # group_id vem da URL da rota, não precisa ser enviado no body
    group_id: Optional[uuid.UUID] = Field(default=None)


class ChannelCategoryRead(ChannelCategoryBase):
    id: uuid.UUID
    group_id: uuid.UUID
    order: int = Field(default=0)
    created_at: datetime
    channel_count: int = Field(default=0)

    model_config = ConfigDict(from_attributes=True)


class ChannelCategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    color: Optional[str] = Field(default=None, max_length=7, pattern=r"^#[0-9A-Fa-f]{6}$")
