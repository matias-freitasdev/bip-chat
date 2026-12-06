from datetime import UTC, datetime
from sqlmodel import select, and_, func

from app.models.notification import Notification


class NotificationRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def create(
        self,
        recipient_id: int,
        actor_id: int | None,
        type: str,
        title: str,
        content: str,
        event_source_id: str,
        event_source_type: str,
        data: str | None = None,
    ) -> Notification:
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type=type,
            title=title,
            content=content,
            event_source_id=event_source_id,
            event_source_type=event_source_type,
            data=data,
        )
        self.session.add(notification)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(notification)
        return notification

    async def get_by_id(self, notification_id: int) -> Notification | None:
        statement = select(Notification).where(Notification.id == notification_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_event_source(
        self,
        event_source_type: str,
        event_source_id: str,
    ) -> Notification | None:
        """Busca notificação existente pelo evento de origem (idempotência)."""
        statement = select(Notification).where(
            and_(
                Notification.event_source_type == event_source_type,
                Notification.event_source_id == event_source_id,
            )
        )
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_recipient(
        self,
        recipient_id: int,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Notification]:
        statement = select(Notification).where(Notification.recipient_id == recipient_id)
        if unread_only:
            statement = statement.where(Notification.read == False)  # noqa: E712
        statement = statement.order_by(Notification.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.exec(statement)
        return result.all()

    async def get_unread_count(self, recipient_id: int) -> int:
        statement = select(func.count()).select_from(Notification).where(
            and_(
                Notification.recipient_id == recipient_id,
                Notification.read == False,  # noqa: E712
            )
        )
        result = await self.session.exec(statement)
        return result.one() or 0

    async def mark_as_read(self, notification_id: int, recipient_id: int) -> Notification | None:
        """Marca uma notificação como lida apenas se pertencer ao destinatário."""
        notification = await self.get_by_id(notification_id)
        if not notification or notification.recipient_id != recipient_id:
            return None
        notification.read = True
        self.session.add(notification)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(notification)
        return notification

    async def mark_all_as_read(self, recipient_id: int) -> int:
        """Marca todas as notificações não lidas do destinatário como lidas."""
        statement = select(Notification).where(
            and_(
                Notification.recipient_id == recipient_id,
                Notification.read == False,  # noqa: E712
            )
        )
        result = await self.session.exec(statement)
        notifications = result.all()
        count = len(notifications)
        for n in notifications:
            n.read = True
            self.session.add(n)
        await self.session.flush()
        await self.session.commit()
        return count

    async def delete(self, notification_id: int, recipient_id: int) -> bool:
        """Exclui uma notificação apenas se pertencer ao destinatário."""
        notification = await self.get_by_id(notification_id)
        if not notification or notification.recipient_id != recipient_id:
            return False
        await self.session.delete(notification)
        await self.session.flush()
        await self.session.commit()
        return True

    async def delete_by_event_source(
        self,
        event_source_type: str,
        event_source_id: str,
    ) -> bool:
        """Exclui a notificação associada a um evento de origem, se existir."""
        notification = await self.get_by_event_source(
            event_source_type=event_source_type,
            event_source_id=event_source_id,
        )
        if not notification:
            return False
        await self.session.delete(notification)
        await self.session.flush()
        await self.session.commit()
        return True
        return True
