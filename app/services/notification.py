from fastapi import HTTPException, status
from sqlmodel import select

from app.models.notification import Notification
from app.models.group_invitation import GroupInvitation
from app.models.user import User
from app.repository.notification import NotificationRepository
from app.repository.group_invitation import GroupInvitationRepository
from app.repository.user import UserRepository
from app.schemas.notification import (
    NotificationCreate,
    NotificationRead,
    UnreadCountResponse,
    NotificationMarkAllReadResponse,
)


def _notification_to_read(notification: Notification) -> NotificationRead:
    return NotificationRead(
        id=notification.id,
        recipient_id=notification.recipient_id,
        actor_id=notification.actor_id,
        type=notification.type,
        title=notification.title,
        content=notification.content,
        event_source_id=notification.event_source_id,
        event_source_type=notification.event_source_type,
        data=notification.data,
        read=notification.read,
        created_at=str(notification.created_at) if notification.created_at else "",
    )


class NotificationService:

    def __init__(
        self,
        session,
        notification_repo: NotificationRepository | None = None,
        user_repo: UserRepository | None = None,
    ) -> None:
        self.session = session
        self.notification_repo = notification_repo or NotificationRepository(session)
        self.user_repo = user_repo or UserRepository(session)

    # ------------------------------------------------------------------
    # Criação de notificação com idempotência
    # ------------------------------------------------------------------

    async def create_notification(
        self,
        recipient_id: int,
        actor_id: int | None,
        type: str,
        title: str,
        content: str,
        event_source_id: str,
        event_source_type: str,
    data: str | None = None,
) -> tuple[NotificationRead, bool]:
        """Criar notificação com idempotência.

        Se já existir uma notificação para o mesmo evento de origem
        (event_source_type + event_source_id), retorna a existente
        em vez de criar uma duplicata.

        Returns:
            (NotificationRead, bool): A notificação e um booleano indicando
            se foi criada (True) ou se já existia (False).
        """
        # Verificar idempotência
        existing = await self.notification_repo.get_by_event_source(
            event_source_type=event_source_type,
            event_source_id=event_source_id,
        )
        if existing:
            return _notification_to_read(existing), False

        # Segurança: um usuário só pode criar notificações para si mesmo
        if actor_id is not None and recipient_id != actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você só pode criar notificações para si mesmo",
            )

        # Verificar que o destinatário existe
        recipient = await self.user_repo.get_by_id(recipient_id)
        if not recipient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Destinatário não encontrado",
            )

        # Verificar que o ator existe (se fornecido)
        if actor_id is not None:
            actor = await self.user_repo.get_by_id(actor_id)
            if not actor:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Ator não encontrado",
                )

        notification = await self.notification_repo.create(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type=type,
            title=title,
            content=content,
            event_source_id=event_source_id,
            event_source_type=event_source_type,
            data=data,
        )
        return _notification_to_read(notification), True

    # ------------------------------------------------------------------
    # Listagem e contagem
    # ------------------------------------------------------------------

    async def list_notifications(
        self,
        recipient_id: int,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[NotificationRead]:
        notifications = await self.notification_repo.get_by_recipient(
            recipient_id=recipient_id,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )
        return [_notification_to_read(n) for n in notifications]

    async def get_unread_count(self, recipient_id: int) -> UnreadCountResponse:
        count = await self.notification_repo.get_unread_count(recipient_id)
        return UnreadCountResponse(count=count)

    # ------------------------------------------------------------------
    # Marcação como lida
    # ------------------------------------------------------------------

    async def mark_as_read(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> NotificationRead | None:
        notification = await self.notification_repo.mark_as_read(
            notification_id=notification_id,
            recipient_id=recipient_id,
        )
        if not notification:
            return None
        return _notification_to_read(notification)

    async def mark_all_as_read(
        self,
        recipient_id: int,
    ) -> int:
        return await self.notification_repo.mark_all_as_read(recipient_id)

    # ------------------------------------------------------------------
    # Exclusão
    # ------------------------------------------------------------------

    async def delete_notification(
        self,
        notification_id: int,
        recipient_id: int,
    ) -> bool:
        return await self.notification_repo.delete(
            notification_id=notification_id,
            recipient_id=recipient_id,
        )
