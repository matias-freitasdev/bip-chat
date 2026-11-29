from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.message import Message
from app.schemas.message import MessageCreate, MessageRead
from app.schemas.conversation import ConversationRead, ConversationDetailRead
from app.services.conversation import ConversationService
from sqlmodel import select, asc


router = APIRouter(prefix="/conversations", tags=["conversations"])


def get_conversation_service(session=Depends(get_session)) -> ConversationService:
    return ConversationService(session)


@router.post("/{conversation_id}/messages", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: int,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
) -> MessageRead:
    """Enviar uma mensagem em uma conversa."""
    return await service.send_message(
        current_user=current_user,
        conversation_id=conversation_id,
        content=message_data.content,
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
    limit: int = 50,
    offset: int = 0,
) -> list[MessageRead]:
    """Listar mensagens de uma conversa com paginação."""
    # Validar limites
    if limit < 1:
        limit = 1
    if limit > 100:
        limit = 100
    if offset < 0:
        offset = 0

    return await service.list_messages(
        conversation_id=conversation_id,
        current_user=current_user,
        limit=limit,
        offset=offset,
    )