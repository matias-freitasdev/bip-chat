from pydantic import BaseModel, Field


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000, description="Conteúdo da mensagem")
    reply_to_id: int | None = Field(default=None, description="ID da mensagem à qual esta é uma resposta")
    client_request_id: str | None = Field(default=None, min_length=1, max_length=128, description="Chave idempotente gerada pelo cliente")


class MessageRead(BaseModel):
    id: int
    sender_id: int
    conversation_id: int
    content: str | None = None
    created_at: str
    sender_name: str | None = None
    sender_avatar_url: str | None = None
    reply_to_id: int | None = None
    reply_to_content: str | None = None
    reply_to_sender_id: int | None = None
    reply_to_sender_name: str | None = None
    is_deleted: bool = False
    deleted_at: str | None = None

    model_config = {"from_attributes": True}
