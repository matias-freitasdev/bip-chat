from datetime import UTC, datetime
from fastapi import HTTPException, status
from sqlmodel import select, and_

from app.models.group_invitation import GroupInvitation
from app.models.group import GroupMember
from app.models.user import User
from app.models.group import Group
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.notification import Notification
from app.repository.group_invitation import GroupInvitationRepository
from app.repository.group import GroupRepository
from app.repository.user import UserRepository
from app.repository.friendship import FriendshipRepository
from app.repository.group import GroupMemberRepository
from app.repository.conversation import ConversationRepository
from app.schemas.group_invitation import (
    GroupInvitationCreate,
    GroupInvitationRead,
    GroupInvitationResponse,
)


def _invitation_to_read(invitation: GroupInvitation) -> GroupInvitationRead:
    return GroupInvitationRead(
        id=invitation.id,
        group_id=invitation.group_id,
        inviter_id=invitation.inviter_id,
        invitee_id=invitation.invitee_id,
        status=invitation.status,
        created_at=str(invitation.created_at) if invitation.created_at else "",
        responded_at=str(invitation.responded_at) if invitation.responded_at else None,
    )


def _invitation_to_response(invitation: GroupInvitation) -> GroupInvitationResponse:
    return GroupInvitationResponse(
        id=invitation.id,
        group_id=invitation.group_id,
        inviter_id=invitation.inviter_id,
        invitee_id=invitation.invitee_id,
        status=invitation.status,
        created_at=str(invitation.created_at) if invitation.created_at else "",
        responded_at=str(invitation.responded_at) if invitation.responded_at else None,
    )


class GroupInvitationService:

    def __init__(
        self,
        session,
        group_invitation_repo: GroupInvitationRepository | None = None,
        group_repo: GroupRepository | None = None,
        member_repo: GroupMemberRepository | None = None,
        user_repo: UserRepository | None = None,
        friendship_repo: FriendshipRepository | None = None,
        conversation_repo: ConversationRepository | None = None,
    ) -> None:
        self.session = session
        self.group_invitation_repo = (
            group_invitation_repo or GroupInvitationRepository(session)
        )
        self.group_repo = group_repo or GroupRepository(session)
        self.member_repo = member_repo or GroupMemberRepository(session)
        self.user_repo = user_repo or UserRepository(session)
        self.friendship_repo = friendship_repo or FriendshipRepository(session)
        self.conversation_repo = conversation_repo or ConversationRepository(session)

    # ------------------------------------------------------------------
    # Criar convite
    # ------------------------------------------------------------------

    async def create_invitation(
        self,
        group_id,
        inviter_id: int,
    invitee_id: int,
) -> tuple[GroupInvitationRead, bool]:
        # Verificar que o grupo existe
        group = await self.group_repo.get_by_id(group_id)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Grupo não encontrado",
            )

        # Verificar que o convidado existe
        invitee = await self.user_repo.get_by_id(invitee_id)
        if not invitee:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário convidado não encontrado",
            )

        # Não pode convidar a si mesmo
        if inviter_id == invitee_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível convidar a si mesmo",
            )

        # O inviter deve ser membro do grupo
        inviter_is_member = await self.member_repo.is_member(group_id, inviter_id)
        if not inviter_is_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas membros do grupo podem convidar",
            )

        # O convite só pode ser feito entre amigos aceitos
        if not await self.friendship_repo.are_friends(inviter_id, invitee_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você só pode convidar usuários que são seus amigos aceitos",
            )

        # Verificar idempotência: não criar convite duplicado pendente
        existing = await self.group_invitation_repo.get_pending_by_group_and_invitee(
            group_id=group_id,
            invitee_id=invitee_id,
        )
        if existing:
            return _invitation_to_read(existing), False

        # Buscar username do inviter para a notificação
        inviter = await self.user_repo.get_by_id(inviter_id)
        inviter_username = inviter.username if inviter else str(inviter_id)

        invitation = await self.group_invitation_repo.create(
            group_id=group_id,
            inviter_id=inviter_id,
            invitee_id=invitee_id,
            status="pending",
        )

        # Notificar o convidado sobre o novo convite (idempotente)
        await self._create_group_invite_received_notification(
            recipient_id=invitee_id,
            actor_id=inviter_id,
            invitation_id=invitation.id,
            group_id=group_id,
            inviter_username=inviter_username,
        )

        await self.session.commit()
        await self.session.refresh(invitation)

        return _invitation_to_read(invitation), True

    # ------------------------------------------------------------------
    # Responder convite (aceitar / recusar)
    # ------------------------------------------------------------------

    async def respond_invitation(
        self,
        invitation_id,
        invitee_id: int,
        accept: bool,
    ) -> GroupInvitationResponse:
        invitation = await self.group_invitation_repo.get_by_id(invitation_id)
        if not invitation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Convite não encontrado",
            )

        if invitation.invitee_id != invitee_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente o convidado pode responder a este convite",
            )

        if invitation.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Convite já foi respondido",
            )

        if accept:
            invitation.status = "accepted"
        else:
            invitation.status = "declined"

        invitation.responded_at = datetime.now(UTC)
        self.session.add(invitation)

        # Se aceito, adicionar GroupMember e ConversationParticipant na mesma transação
        if accept:
            # Verificar se já é membro do grupo
            already_member = await self.member_repo.is_member(
                invitation.group_id, invitee_id
            )
            if not already_member:
                member = GroupMember(
                    group_id=invitation.group_id,
                    user_id=invitee_id,
                    role="MEMBER",
                )
                self.session.add(member)

            # Garantir o convidado como participante de TODAS as conversas
            # (canais) do grupo, não apenas da primeira. Sem isso, quem entra
            # por convite recebe 403 ao abrir canais criados antes da entrada.
            result = await self.session.exec(
                select(Conversation).where(Conversation.group_id == invitation.group_id)
            )
            conversations = result.all()
            if not conversations:
                conversation = Conversation(group_id=invitation.group_id)
                self.session.add(conversation)
                await self.session.flush()
                conversations = [conversation]

            for conversation in conversations:
                already_participant = await self.conversation_repo.check_participation(
                    conversation.id, invitee_id
                )
                if not already_participant:
                    participant = ConversationParticipant(
                        user_id=invitee_id,
                        conversation_id=conversation.id,
                    )
                    self.session.add(participant)

        # Notificar o inviter sobre a resposta (idempotente)
        invitee = await self.user_repo.get_by_id(invitee_id)
        invitee_username = invitee.username if invitee else str(invitee_id)

        if accept:
            await self._create_group_invite_accepted_notification(
                recipient_id=invitation.inviter_id,
                actor_id=invitee_id,
                invitation_id=invitation.id,
                group_id=invitation.group_id,
                invitee_username=invitee_username,
            )
        else:
            await self._create_group_invite_rejected_notification(
                recipient_id=invitation.inviter_id,
                actor_id=invitee_id,
                invitation_id=invitation.id,
                group_id=invitation.group_id,
                invitee_username=invitee_username,
            )

        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(invitation)

        return _invitation_to_response(invitation)

    # ------------------------------------------------------------------
    # Notificações automáticas de convites de grupo
    # ------------------------------------------------------------------

    async def _create_group_invite_received_notification(
        self,
        recipient_id: int,
        actor_id: int,
        invitation_id,
        group_id,
        inviter_username: str,
    ) -> None:
        """Criar notificação de convite de grupo recebido (idempotente)."""
        existing = await self.group_invitation_repo.session.exec(
            select(Notification).where(
                and_(
                    Notification.recipient_id == recipient_id,
                    Notification.event_source_type == "group_invite",
                    Notification.event_source_id == str(invitation_id),
                )
            )
        )
        if existing.first():
            return
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type="group_invite_received",
            title="Novo convite de grupo",
            content=f"{inviter_username} convidou você para participar de um grupo",
            event_source_id=str(invitation_id),
            event_source_type="group_invite",
        )
        self.session.add(notification)
        await self.session.flush()

    async def _create_group_invite_accepted_notification(
        self,
        recipient_id: int,
        actor_id: int,
        invitation_id,
        group_id,
        invitee_username: str,
    ) -> None:
        """Criar notificação de convite de grupo aceito (idempotente)."""
        existing = await self.group_invitation_repo.session.exec(
            select(Notification).where(
                and_(
                    Notification.recipient_id == recipient_id,
                    Notification.event_source_type == "group_invite_accepted",
                    Notification.event_source_id == str(invitation_id),
                )
            )
        )
        if existing.first():
            return
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type="group_invite_accepted",
            title="Convite de grupo aceito",
            content=f"{invitee_username} aceitou seu convite para o grupo",
            event_source_id=str(invitation_id),
            event_source_type="group_invite_accepted",
        )
        self.session.add(notification)
        await self.session.flush()

    async def _create_group_invite_rejected_notification(
        self,
        recipient_id: int,
        actor_id: int,
        invitation_id,
        group_id,
        invitee_username: str,
    ) -> None:
        """Criar notificação de convite de grupo recusado (idempotente)."""
        existing = await self.group_invitation_repo.session.exec(
            select(Notification).where(
                and_(
                    Notification.recipient_id == recipient_id,
                    Notification.event_source_type == "group_invite_rejected",
                    Notification.event_source_id == str(invitation_id),
                )
            )
        )
        if existing.first():
            return
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type="group_invite_rejected",
            title="Convite de grupo recusado",
            content=f"{invitee_username} recusou seu convite para o grupo",
            event_source_id=str(invitation_id),
            event_source_type="group_invite_rejected",
        )
        self.session.add(notification)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Listar convites pendentes do usuário
    # ------------------------------------------------------------------

    async def list_pending_by_invitee(
        self,
        invitee_id: int,
    ) -> list[GroupInvitationRead]:
        invitations = await self.group_invitation_repo.get_pending_by_invitee(
            invitee_id=invitee_id
        )
        return [_invitation_to_read(i) for i in invitations]

    # ------------------------------------------------------------------
    # Excluir convite
    # ------------------------------------------------------------------

    async def delete_invitation(
        self,
        invitation_id,
        inviter_id: int,
    ) -> bool:
        invitation = await self.group_invitation_repo.get_by_id(invitation_id)
        if not invitation:
            return False

        if invitation.inviter_id != inviter_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente o criador do convite pode excluí-lo",
            )

        await self.group_invitation_repo.delete(invitation)
        return True
