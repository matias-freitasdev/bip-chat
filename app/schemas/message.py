from pydantic import BaseModel, Field


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000, description="Conteúdo da mensagem")


class MessageRead(BaseModel):
    id: int
    sender_id: int
    conversation_id: int
    content: str
    created_at: str

    model_config = {"from_attributes": True}