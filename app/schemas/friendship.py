from pydantic import BaseModel, ConfigDict, Field


class FriendshipCreate(BaseModel):
    addressee_id: int = Field(description="ID do usuário que receberá a solicitação")


class FriendshipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_low_id: int
    user_high_id: int
    requester_id: int
    addressee_id: int
    status: str
    created_at: str
    updated_at: str


class FriendshipStatus(BaseModel):
    user_id: int
    status: str  # none, pending_sent, pending_received, accepted
    friendship_id: int | None = None
    requester_id: int | None = None
    addressee_id: int | None = None
