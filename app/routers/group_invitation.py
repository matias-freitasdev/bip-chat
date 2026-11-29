import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.schemas.group_invitation import (
    GroupInvitationCreateRequest,
    GroupInvitationRead,
    GroupInvitationResponse,
    GroupInvitationRespondRequest,
)
from app.services.group_invitation import GroupInvitationService
from app.repository.group_invitation import GroupInvitationRepository
from app.repository.group import GroupRepository
from app.repository.user import UserRepository
from app.repository.friendship import FriendshipRepository
from app.repository.group import GroupMemberRepository
from app.repository.conversation import ConversationRepository


router = APIRouter(prefix="/groups", tags=["group-invitations"])


def get_group_invitation_service(session: AsyncSession = Depends(get_session)) -> GroupInvitationService:
    return GroupInvitationService(
        session,
        group_invitation_repo=GroupInvitationRepository(session),
        group_repo=GroupRepository(session),
        member_repo=GroupMemberRepository(session),
        user_repo=UserRepository(session),
        friendship_repo=FriendshipRepository(session),
        conversation_repo=ConversationRepository(session),
    )


@router.post(
    "/{group_id}/invitations",
    response_model=GroupInvitationRead,
)
async def create_group_invitation(
    group_id: uuid.UUID,
    data: GroupInvitationCreateRequest,
    current_user: User = Depends(get_current_user),
    service: GroupInvitationService = Depends(get_group_invitation_service),
):
    """Convidar um amigo para participar de um grupo."""
    invitation, created = await service.create_invitation(
        group_id=group_id,
        inviter_id=current_user.id,
        invitee_id=data.invitee_id,
    )
    if created:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=invitation.model_dump(mode="json"))
    return invitation


@router.get("/invitations/pending", response_model=list[GroupInvitationRead])
async def list_pending_invitations(
    current_user: User = Depends(get_current_user),
    service: GroupInvitationService = Depends(get_group_invitation_service),
):
    """Listar convites de grupo pendentes recebidos pelo usuário autenticado."""
    return await service.list_pending_by_invitee(invitee_id=current_user.id)


@router.post("/invitations/{invitation_id}/respond", response_model=GroupInvitationResponse)
async def respond_group_invitation(
    invitation_id: uuid.UUID,
    data: GroupInvitationRespondRequest,
    current_user: User = Depends(get_current_user),
    service: GroupInvitationService = Depends(get_group_invitation_service),
):
    """Aceitar ou recusar um convite de grupo."""
    return await service.respond_invitation(
        invitation_id=invitation_id,
        invitee_id=current_user.id,
        accept=data.accept,
    )


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group_invitation(
    invitation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupInvitationService = Depends(get_group_invitation_service),
):
    """Excluir um convite de grupo (apenas o criador pode excluir)."""
    deleted = await service.delete_invitation(
        invitation_id=invitation_id,
        inviter_id=current_user.id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Convite não encontrado",
        )
    return None
