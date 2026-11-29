from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.responses import JSONResponse
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User as UserDB
from app.repository.conversation import ConversationRepository
from app.repository.friendship import FriendshipRepository
from app.repository.notification import NotificationRepository
from app.repository.user import UserRepository
from app.schemas.friendship import FriendshipCreate, FriendshipRead, FriendshipStatus
from app.services.friendship import FriendshipService

router = APIRouter(prefix="/friendships", tags=["friendships"])


def get_friendship_service(session: AsyncSession = Depends(get_session)) -> FriendshipService:
    return FriendshipService(
        friendship_repo=FriendshipRepository(session),
        conversation_repo=ConversationRepository(session),
        user_repo=UserRepository(session),
        notification_repo=NotificationRepository(session),
    )


@router.post("/request", response_model=FriendshipRead)
async def send_friend_request(
    request: FriendshipCreate,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Enviar solicitação de amizade para outro usuário."""
    friendship_read, is_new = await service.send_request(current_user.id, request.addressee_id)
    status_code = status.HTTP_201_CREATED if is_new else status.HTTP_200_OK
    return JSONResponse(
        status_code=status_code,
        content=friendship_read.model_dump(),
    )


@router.get("/requests/received", response_model=list[FriendshipRead])
async def get_received_requests(
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Listar solicitações de amizade recebidas (pendentes)."""
    return await service.get_requests_received(current_user.id)


@router.get("/requests/sent", response_model=list[FriendshipRead])
async def get_sent_requests(
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Listar solicitações de amizade enviadas (pendentes)."""
    return await service.get_requests_sent(current_user.id)


@router.post("/{friendship_id}/accept", response_model=FriendshipRead)
async def accept_friend_request(
    friendship_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Aceitar solicitação de amizade. Apenas o destinatário pode aceitar."""
    return await service.accept_request(friendship_id, current_user.id)


@router.post("/{friendship_id}/decline", status_code=status.HTTP_204_NO_CONTENT)
async def decline_friend_request(
    friendship_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Recusar solicitação de amizade. Apenas o destinatário pode recusar."""
    await service.decline_request(friendship_id, current_user.id)
    return None


@router.delete("/{friendship_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_friend_request(
    friendship_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Cancelar solicitação de amizade enviada. Apenas o remetente pode cancelar."""
    await service.cancel_request(friendship_id, current_user.id)
    return None


@router.get("", response_model=list[FriendshipRead])
async def list_friends(
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Listar amigos (amizades aceitas) do usuário autenticado."""
    return await service.get_friends(current_user.id)


@router.delete("/{friendship_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
async def remove_friendship(
    friendship_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Remover amizade e excluir conversa, participantes e mensagens associadas."""
    await service.remove_friendship(friendship_id, current_user.id)
    return None


@router.get("/status/{other_user_id}", response_model=FriendshipStatus)
async def get_friendship_status(
    other_user_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: FriendshipService = Depends(get_friendship_service),
):
    """Consultar estado da amizade entre o usuário autenticado e outro usuário.

    Retorna: none, pending_sent, pending_received, accepted
    """
    return await service.get_status_between(current_user.id, other_user_id)
