from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    recipient_id: int | None = Field(default=None, description="ID do usuário com quem deseja conversar")
    recipient_username: str | None = Field(default=None, description="Username do usuário com quem deseja conversar")


class ConversationParticipantRead(BaseModel):
    user_id: int
    joined_at: str = Field(description="Data que entrou na conversa")

    model_config = {"from_attributes": True}


class ConversationRead(BaseModel):
    id: int
    created_at: str
    participants: list[ConversationParticipantRead] = []
    other_username: str | None = None

    model_config = {"from_attributes": True}


class ConversationDetailRead(BaseModel):
    id: int
    created_at: str
    participants: list[ConversationParticipantRead]
    other_username: str | None = None

    model_config = {"from_attributes": True}