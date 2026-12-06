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
from app.websocket.connection_manager import manager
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
    response, created = await service.send_message_with_status(
        current_user=current_user,
        conversation_id=conversation_id,
        content=message_data.content,
        reply_to_id=message_data.reply_to_id,
        client_request_id=message_data.client_request_id,
    )

    # Broadcast via WebSocket apenas quando uma nova mensagem foi persistida.
    # Reenvios idempotentes não devem gerar evento duplicado.
    if created:
        broadcast_message = {
            "type": "message",
            "data": {
                "id": response.id,
                "conversation_id": response.conversation_id,
                "sender_id": response.sender_id,
                "sender_name": response.sender_name,
                "sender_avatar_url": response.sender_avatar_url,
                "content": response.content,
                "created_at": response.created_at if response.created_at else "",
                "reply_to_id": response.reply_to_id,
                "reply_to_content": response.reply_to_content,
                "reply_to_sender_id": response.reply_to_sender_id,
                "reply_to_sender_name": response.reply_to_sender_name,
            },
        }
        await manager.broadcast_to_conversation(
            conversation_id, broadcast_message, exclude_user_id=current_user.id
        )

    return response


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


@router.delete("/{conversation_id}/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    conversation_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
) -> None:
    """Excluir logicamente uma mensagem própria (prazo de 60 segundos)."""
    await service.delete_message(
        current_user=current_user,
        conversation_id=conversation_id,
        message_id=message_id,
    )

    # Broadcast via WebSocket para todos os participantes da conversa
    broadcast_message = {
        "type": "message.deleted",
        "data": {
            "message_id": message_id,
            "conversation_id": conversation_id,
            "deleted_by": current_user.id,
        },
    }
    await manager.broadcast_to_conversation(
        conversation_id, broadcast_message
    )