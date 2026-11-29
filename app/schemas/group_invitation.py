from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field, ConfigDict


class GroupInvitationBase(BaseModel):
    group_id: uuid.UUID
    invitee_id: int


class GroupInvitationCreate(GroupInvitationBase):
    pass


class GroupInvitationCreateRequest(BaseModel):
    invitee_id: int


class GroupInvitationRead(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    inviter_id: int
    invitee_id: int
    status: str
    created_at: str
    responded_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GroupInvitationResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    inviter_id: int
    invitee_id: int
    status: str
    created_at: str
    responded_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GroupInvitationRespondRequest(BaseModel):
    accept: bool
