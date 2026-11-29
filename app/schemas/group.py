from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field, ConfigDict


class GroupBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    image_url: Optional[str] = Field(default=None, max_length=500)


class GroupCreate(GroupBase):
    pass


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    image_url: Optional[str] = Field(default=None, max_length=500)


class GroupMemberRead(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    user_id: int
    role: str
    joined_at: str

    model_config = ConfigDict(from_attributes=True)


class GroupRead(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    owner_id: Optional[int] = None
    created_at: str
    updated_at: str
    members: list[GroupMemberRead] = []

    model_config = ConfigDict(from_attributes=True)


class GroupMemberAdd(BaseModel):
    user_id: int


class GroupRoleChange(BaseModel):
    role: str
