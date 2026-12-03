from __future__ import annotations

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
    roles: list[GroupRoleRead] = []
    joined_at: str

    model_config = ConfigDict(from_attributes=True)


class GroupRead(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    invite_code: Optional[str] = None
    owner_id: Optional[int] = None
    created_at: str
    updated_at: str
    members: list[GroupMemberRead] = []

    model_config = ConfigDict(from_attributes=True)


class GroupMemberAdd(BaseModel):
    user_id: int


class GroupRoleChange(BaseModel):
    role: str


# ------------------------------------------------------------------
# Schemas para código de convite de grupo
# ------------------------------------------------------------------


class GroupInviteCodeRead(BaseModel):
    group_id: uuid.UUID
    invite_code: Optional[str] = None
    is_active: bool = False


class GroupInviteCodeGenerate(BaseModel):
    pass


class GroupJoinByCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20)


class GroupJoinByCodeResponse(BaseModel):
    group_id: uuid.UUID
    group_name: str
    image_url: Optional[str] = None
    member_count: int = 0

    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------
# Schemas para cargos personalizados de grupo
# ------------------------------------------------------------------


class GroupRoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    color: str = Field(default="#6E6960", max_length=7, pattern=r"^#[0-9A-Fa-f]{6}$")
    order: int = Field(default=0, ge=0)


class GroupRoleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=50)
    color: Optional[str] = Field(default=None, max_length=7, pattern=r"^#[0-9A-Fa-f]{6}$")
    order: Optional[int] = Field(default=None, ge=0)


class GroupRoleRead(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    name: str
    color: str
    order: int
    created_at: str

    model_config = ConfigDict(from_attributes=True)


class GroupRoleAssign(BaseModel):
    role_id: uuid.UUID
