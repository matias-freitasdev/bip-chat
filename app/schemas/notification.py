from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field, ConfigDict


class NotificationBase(BaseModel):
    recipient_id: int
    actor_id: Optional[int] = Field(default=None)
    type: str = Field(min_length=1, max_length=50)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=1000)
    event_source_id: str = Field(min_length=1, max_length=255)
    event_source_type: str = Field(min_length=1, max_length=50)
    data: Optional[str] = Field(default=None, max_length=4000)


class NotificationCreate(NotificationBase):
    pass


class NotificationCreateRequest(BaseModel):
    recipient_id: int
    type: str = Field(min_length=1, max_length=50)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=1000)
    event_source_id: str = Field(min_length=1, max_length=255)
    event_source_type: str = Field(min_length=1, max_length=50)
    data: Optional[str] = Field(default=None, max_length=4000)


class NotificationRead(BaseModel):
    id: int
    recipient_id: int
    actor_id: Optional[int] = None
    type: str
    title: str
    content: str
    event_source_id: str
    event_source_type: str
    data: Optional[str] = None
    read: bool
    created_at: str

    model_config = ConfigDict(from_attributes=True)


class UnreadCountResponse(BaseModel):
    count: int


class NotificationMarkReadRequest(BaseModel):
    notification_id: int


class NotificationMarkAllReadResponse(BaseModel):
    marked_count: int
