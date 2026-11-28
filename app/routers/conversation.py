from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.repository.conversation import ConversationRepository
from app.repository.friendship import FriendshipRepository
from app.repository.user import UserRepository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationParticipantRead,
    ConversationDetailRead,
)
from app.services.conversation import ConversationService
from sqlmodel import select


router = APIRouter(prefix="/conversations", tags=["conversations"])


def get_conversation_service(session=Depends(get_session)) -> ConversationService:
    return ConversationService(
        session,
        friendship_repo=FriendshipRepository(session),
    )


@router.post("/", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    data: ConversationCreate,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
):
    """Criar uma conversa privada com outro usuário."""
    conversation = await service.create_private_conversation(
        current_user=current_user,
        recipient_id=data.recipient_id,
        recipient_username=data.recipient_username,
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário destinatário não encontrado",
        )
    return conversation


@router.get("/", response_model=list[ConversationRead])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
) -> list[ConversationRead]:
    """Listar conversas do usuário autenticado."""
    return await service.list_user_conversations(current_user)


@router.get("/{conversation_id}", response_model=ConversationDetailRead)
async def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationDetailRead:
    """Obter detalhes de uma conversa."""
    conversation = await service.get_conversation_details(
        conversation_id=conversation_id, current_user=current_user
    )
    return conversation


@router.get(
    "/existing/{other_user_id}",
    response_model=ConversationDetailRead | None,
)
async def get_existing(
    other_user_id: int,
    current_user: User = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
):
    """Buscar conversa existente entre o usuário atual e outro usuário."""
    conversation = await service.get_existing_conversation(
        current_user=current_user, other_user_id=other_user_id
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma conversa encontrada entre esses usuários",
        )
    return conversation