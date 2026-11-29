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


class ChannelCreateRequest(ChannelBase):
    """Schema de requisição para criação de canal via API.
    
    group_id vem da URL, conversation_id é criado pelo serviço,
    created_by vem do usuário autenticado.
    """
    pass


class ChannelRead(ChannelBase):
    id: uuid.UUID
    group_id: uuid.UUID
    conversation_id: int
    created_by: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChannelUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    topic: Optional[str] = Field(default=None, max_length=500)
