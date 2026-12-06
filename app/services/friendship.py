from datetime import UTC, datetime
from sqlalchemy.exc import IntegrityError
from sqlmodel import and_

from fastapi import HTTPException, status

from app.models.friendship import Friendship
from app.models.notification import Notification
from app.repository.friendship import FriendshipRepository
from app.repository.conversation import ConversationRepository
from app.repository.user import UserRepository
from app.repository.notification import NotificationRepository
from app.schemas.friendship import FriendshipCreate, FriendshipRead, FriendshipStatus
from app.routers.websocket import manager, notification_manager
from app.socketio_server import sio


class FriendshipError(Exception):
    pass


class FriendshipService:

    def __init__(
        self,
        friendship_repo: FriendshipRepository,
        conversation_repo: ConversationRepository,
        user_repo: UserRepository,
        notification_repo: NotificationRepository | None = None,
    ):
        self.friendship_repo = friendship_repo
        self.conversation_repo = conversation_repo
        self.user_repo = user_repo
        self.session = friendship_repo.session
        self.notification_repo = (
            notification_repo or NotificationRepository(self.session)
        )

    def _friendship_to_read(self, friendship: Friendship, current_user_id: int) -> FriendshipRead:
        return FriendshipRead(
            id=friendship.id,
            user_low_id=friendship.user_low_id,
            user_high_id=friendship.user_high_id,
            requester_id=friendship.requester_id,
            addressee_id=friendship.addressee_id,
            status=friendship.status,
            created_at=str(friendship.created_at) if friendship.created_at else "",
            updated_at=str(friendship.updated_at) if friendship.updated_at else "",
        )

    def _status_for_user(self, friendship: Friendship, current_user_id: int) -> FriendshipStatus:
        if friendship.requester_id == current_user_id:
            direction = "pending_sent"
        else:
            direction = "pending_received"
        return FriendshipStatus(
            user_id=current_user_id,
            status=friendship.status if friendship.status == "accepted" else direction,
            friendship_id=friendship.id,
            requester_id=friendship.requester_id,
            addressee_id=friendship.addressee_id,
        )

    async def send_request(self, current_user_id: int, addressee_id: int) -> tuple[FriendshipRead, bool]:
        """Enviar solicitação de amizade.

        Retorna (FriendshipRead, is_new) onde is_new indica se foi criada nova solicitação.
        """
        if current_user_id == addressee_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível enviar solicitação para si mesmo",
            )

        # Verificar se os usuários existem
        requester = await self.user_repo.get_by_id(current_user_id)
        addressee = await self.user_repo.get_by_id(addressee_id)
        if not requester or not addressee:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        # Verificar par canônico existente
        existing = await self.friendship_repo.get_by_canonical_pair(current_user_id, addressee_id)
        if existing:
            if existing.status == "accepted":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Usuários já são amigos",
                )
            if existing.status == "pending":
                if existing.addressee_id == current_user_id:
                    # O usuário autenticado é o destinatário de uma solicitação pendente.
                    # Aceitar a existente em vez de duplicar (e avisar o remetente).
                    accepted = await self.friendship_repo.update_status(existing, "accepted")
                    await self._mark_friend_request_notification_read(accepted.id, current_user_id)
                    addressee_username = requester.username if requester else str(current_user_id)
                    await self._create_friend_request_accepted_notification(
                        recipient_id=accepted.requester_id,
                        actor_id=current_user_id,
                        friendship_id=accepted.id,
                        addressee_username=addressee_username,
                    )
                    await self.session.commit()
                    await self.session.refresh(accepted)
                    await self._emit_friend_request_accepted(accepted, addressee_username)
                    await self._emit_unread_count(current_user_id)
                    return self._friendship_to_read(accepted, current_user_id), False
                else:
                    # O usuário autenticado é o remetente de uma solicitação pendente
                    return self._friendship_to_read(existing, current_user_id), False

        # Tentar criar nova amizade (com proteção contra condição de corrida)
        low, high = self.friendship_repo._canonical_ids(current_user_id, addressee_id)
        try:
            friendship = await self.friendship_repo.create(
                user_low_id=low,
                user_high_id=high,
                requester_id=current_user_id,
                addressee_id=addressee_id,
            )
        except IntegrityError:
            await self.friendship_repo.session.rollback()
            # Condição de corrida: outra transação criou primeiro
            existing = await self.friendship_repo.get_by_canonical_pair(current_user_id, addressee_id)
            if existing:
                if existing.status == "pending" and existing.addressee_id == current_user_id:
                    accepted = await self.friendship_repo.update_status(existing, "accepted")
                    await self._create_notification_after_accept(accepted, current_user_id)
                    addressee_username = requester.username if requester else str(current_user_id)
                    await self.session.commit()
                    await self.session.refresh(accepted)
                    await self._emit_friend_request_accepted(accepted, addressee_username)
                    return self._friendship_to_read(accepted, current_user_id), False
                await self.session.commit()
                await self.session.refresh(existing)
                return self._friendship_to_read(existing, current_user_id), False
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não foi possível criar a solicitação de amizade",
            )

        # Notificar o addressee sobre a nova solicitação de amizade (idempotente)
        requester_username = requester.username if requester else str(current_user_id)
        await self._create_friend_request_notification(
            recipient_id=addressee_id,
            actor_id=current_user_id,
            friendship_id=friendship.id,
            requester_username=requester_username,
        )

        await self.session.commit()
        await self.session.refresh(friendship)

        # Broadcast em tempo real para o addressee
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_request_received",
                    "data": {
                        "friendship_id": friendship.id,
                        "requester_id": current_user_id,
                        "addressee_id": addressee_id,
                        "requester_username": requester_username,
                        "created_at": str(friendship.created_at) if friendship.created_at else "",
                    },
                },
                to=f"user:{addressee_id}",
            )
            unread = await self.notification_repo.get_unread_count(addressee_id)
            await sio.emit(
                "notification:unread_count",
                {"count": unread},
                to=f"user:{addressee_id}",
            )
        except Exception:
            # Não falhar a requisição por erro de broadcast
            pass

        return self._friendship_to_read(friendship, current_user_id), True

    async def accept_request(self, friendship_id: int, current_user_id: int) -> FriendshipRead:
        """Aceitar solicitação de amizade. Apenas o destinatário pode aceitar."""
        friendship = await self.friendship_repo.get_by_id(friendship_id)
        if not friendship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Solicitação de amizade não encontrada",
            )

        if friendship.addressee_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o destinatário pode aceitar a solicitação",
            )

        if friendship.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Solicitação não está pendente",
            )

        accepted = await self.friendship_repo.update_status(friendship, "accepted")

        # Marcar a notificação de solicitação recebida como lida para o destinatário
        try:
            existing_notif = await self.notification_repo.get_by_event_source(
                event_source_type="friend_request",
                event_source_id=str(friendship_id),
            )
            if existing_notif and existing_notif.recipient_id == current_user_id:
                await self.notification_repo.mark_as_read(existing_notif.id, current_user_id)
        except Exception:
            pass

        # Notificar o requester que a solicitação foi aceita (idempotente)
        addressee = await self.user_repo.get_by_id(current_user_id)
        addressee_username = addressee.username if addressee else str(current_user_id)
        await self._create_friend_request_accepted_notification(
            recipient_id=friendship.requester_id,
            actor_id=current_user_id,
            friendship_id=friendship.id,
            addressee_username=addressee_username,
        )

        await self.session.commit()
        await self.session.refresh(accepted)

        # Atualizar contador de não lidas para o destinatário
        try:
            from app.services.notification import NotificationService
            from app.repository.notification import NotificationRepository
            notif_service = NotificationService(self.session, notification_repo=NotificationRepository(self.session))
            unread = await notif_service.get_unread_count(current_user_id)
            await sio.emit(
                "notification:unread_count",
                {"count": unread.count},
                to=f"user:{current_user_id}",
            )
        except Exception:
            pass

        # Broadcast em tempo real para o requester
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_request_accepted",
                    "data": {
                        "friendship_id": friendship.id,
                        "requester_id": friendship.requester_id,
                        "addressee_id": current_user_id,
                        "addressee_username": addressee_username,
                    },
                },
                to=f"user:{friendship.requester_id}",
            )
        except Exception:
            # Não falhar a requisição por erro de broadcast
            pass

        return self._friendship_to_read(accepted, current_user_id)

    async def decline_request(self, friendship_id: int, current_user_id: int) -> None:
        """Recusar solicitação de amizade. Apenas o destinatário pode recusar."""
        friendship = await self.friendship_repo.get_by_id(friendship_id)
        if not friendship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Solicitação de amizade não encontrada",
            )

        if friendship.addressee_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o destinatário pode recusar a solicitação",
            )

        if friendship.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Solicitação não está pendente",
            )

        requester_id = friendship.requester_id
        friendship_pk = friendship.id
        await self.friendship_repo.delete(friendship)

        # Remover a notificação pendente para que ela não fique "presa".
        try:
            await self.notification_repo.delete_by_event_source(
                event_source_type="friend_request",
                event_source_id=str(friendship_pk),
            )
        except Exception:
            pass

        # Avisar o remetente em tempo real para retirar o pedido da lista de enviados.
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_request_declined",
                    "data": {
                        "friendship_id": friendship_pk,
                        "requester_id": requester_id,
                        "addressee_id": current_user_id,
                    },
                },
                to=f"user:{requester_id}",
            )
            unread = await self.notification_repo.get_unread_count(current_user_id)
            await sio.emit(
                "notification:unread_count",
                {"count": unread},
                to=f"user:{current_user_id}",
            )
        except Exception:
            pass

    async def cancel_request(self, friendship_id: int, current_user_id: int) -> None:
        """Cancelar solicitação de amizade enviada. Apenas o remetente pode cancelar."""
        friendship = await self.friendship_repo.get_by_id(friendship_id)
        if not friendship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Solicitação de amizade não encontrada",
            )

        if friendship.requester_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o remetente pode cancelar a solicitação",
            )

        if friendship.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Solicitação não está pendente",
            )

        addressee_id = friendship.addressee_id
        friendship_pk = friendship.id
        requester = await self.user_repo.get_by_id(current_user_id)
        requester_username = requester.username if requester else str(current_user_id)
        await self.friendship_repo.delete(friendship)

        # Remover a notificação pendente do destinatário.
        try:
            await self.notification_repo.delete_by_event_source(
                event_source_type="friend_request",
                event_source_id=str(friendship_pk),
            )
        except Exception:
            pass

        # Avisar o destinatário em tempo real para retirar o pedido da lista de recebidos.
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_request_cancelled",
                    "data": {
                        "friendship_id": friendship_pk,
                        "requester_id": current_user_id,
                        "addressee_id": addressee_id,
                        "requester_username": requester_username,
                    },
                },
                to=f"user:{addressee_id}",
            )
            unread = await self.notification_repo.get_unread_count(addressee_id)
            await sio.emit(
                "notification:unread_count",
                {"count": unread},
                to=f"user:{addressee_id}",
            )
        except Exception:
            pass

    async def get_requests_received(self, current_user_id: int) -> list[FriendshipRead]:
        """Listar solicitações de amizade recebidas (pendentes)."""
        requests = await self.friendship_repo.get_requests_received(current_user_id)
        return [self._friendship_to_read(r, current_user_id) for r in requests]

    async def get_requests_sent(self, current_user_id: int) -> list[FriendshipRead]:
        """Listar solicitações de amizade enviadas (pendentes)."""
        requests = await self.friendship_repo.get_requests_sent(current_user_id)
        return [self._friendship_to_read(r, current_user_id) for r in requests]

    async def get_friends(self, current_user_id: int) -> list[FriendshipRead]:
        """Listar amigos (amizades aceitas) do usuário."""
        friends = await self.friendship_repo.get_friends(current_user_id)
        return [self._friendship_to_read(f, current_user_id) for f in friends]

    async def remove_friendship(self, friendship_id: int, current_user_id: int) -> None:
        """Remover amizade e limpar conversa associada em transação única.

        Exclui: amizade, conversa, participantes e mensagens.
        Encerra conexões WebSocket relacionadas.
        """
        friendship = await self.friendship_repo.get_by_id(friendship_id)
        if not friendship:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Amizade não encontrada",
            )

        # Qualquer um dos dois pode remover
        if friendship.requester_id != current_user_id and friendship.addressee_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você não é parte desta amizade",
            )

        if friendship.status != "accepted":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Apenas amizades aceitas podem ser removidas",
            )

        try:
            from app.models.conversation import Conversation
            from app.models.conversation_participant import ConversationParticipant
            from app.models.message import Message
            from sqlmodel import select

            other_user_id = (
                friendship.addressee_id
                if friendship.requester_id == current_user_id
                else friendship.requester_id
            )
            friendship_pk = friendship.id
            remover = await self.user_repo.get_by_id(current_user_id)
            remover_username = remover.username if remover else str(current_user_id)

            # Encontrar conversas onde ambos participam
            stmt = select(ConversationParticipant).where(
                ConversationParticipant.user_id.in_([friendship.user_low_id, friendship.user_high_id])
            )
            result = await self.friendship_repo.session.exec(stmt)
            participants = result.all()

            conv_ids = set()
            for p in participants:
                conv_ids.add(p.conversation_id)

            conversations_to_delete = []
            for conv_id in conv_ids:
                # Verificar se ambos participam desta conversa
                stmt2 = select(ConversationParticipant).where(
                    and_(
                        ConversationParticipant.conversation_id == conv_id,
                        ConversationParticipant.user_id.in_([friendship.user_low_id, friendship.user_high_id]),
                    )
                )
                result2 = await self.friendship_repo.session.exec(stmt2)
                participants_in_conv = result2.all()
                if len(participants_in_conv) == 2:
                    conversations_to_delete.append(conv_id)

            for conv_id in conversations_to_delete:
                # Encerrar conexões WebSocket desta conversa
                if conv_id in manager.connections:
                    for ws in list(manager.connections[conv_id].keys()):
                        try:
                            await ws.close(code=status.WS_1001_GOING_AWAY)
                        except Exception:
                            pass
                    manager.connections[conv_id] = {}

                # Deletar mensagens da conversa
                stmt3 = select(Message).where(Message.conversation_id == conv_id)
                result3 = await self.friendship_repo.session.exec(stmt3)
                messages = result3.all()
                for msg in messages:
                    await self.friendship_repo.session.delete(msg)

                # Deletar participantes da conversa
                stmt4 = select(ConversationParticipant).where(ConversationParticipant.conversation_id == conv_id)
                result4 = await self.friendship_repo.session.exec(stmt4)
                conv_participants = result4.all()
                for cp in conv_participants:
                    await self.friendship_repo.session.delete(cp)

                # Deletar a conversa
                stmt5 = select(Conversation).where(Conversation.id == conv_id)
                result5 = await self.friendship_repo.session.exec(stmt5)
                conversation = result5.first()
                if conversation:
                    await self.friendship_repo.session.delete(conversation)

            # Deletar a amizade
            await self.friendship_repo.delete(friendship)

        except Exception:
            await self.friendship_repo.session.rollback()
            raise

        # Avisar o outro usuário em tempo real para remover o amigo e a conversa.
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_removed",
                    "data": {
                        "friendship_id": friendship_pk,
                        "user_id": current_user_id,
                        "other_user_id": other_user_id,
                        "username": remover_username,
                    },
                },
                to=f"user:{other_user_id}",
            )
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Notificações automáticas de amizade
    # ------------------------------------------------------------------

    async def _create_friend_request_notification(
        self,
        recipient_id: int,
        actor_id: int,
        friendship_id: int,
        requester_username: str,
    ) -> None:
        """Criar notificação de solicitação de amizade recebida (idempotente)."""
        existing = await self.notification_repo.get_by_event_source(
            event_source_type="friend_request",
            event_source_id=str(friendship_id),
        )
        if existing:
            return
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type="friend_request_received",
            title="Nova solicitação de amizade",
            content=f"{requester_username} enviou uma solicitação de amizade",
            event_source_id=str(friendship_id),
            event_source_type="friend_request",
        )
        self.session.add(notification)
        await self.session.flush()

    async def _create_friend_request_accepted_notification(
        self,
        recipient_id: int,
        actor_id: int,
        friendship_id: int,
        addressee_username: str,
    ) -> None:
        """Criar notificação de solicitação de amizade aceita (idempotente)."""
        existing = await self.notification_repo.get_by_event_source(
            event_source_type="friend_request_accepted",
            event_source_id=str(friendship_id),
        )
        if existing:
            return
        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type="friend_request_accepted",
            title="Solicitação de amizade aceita",
            content=f"{addressee_username} aceitou sua solicitação de amizade",
            event_source_id=str(friendship_id),
            event_source_type="friend_request_accepted",
        )
        self.session.add(notification)
        await self.session.flush()

    async def _create_notification_after_accept(
        self,
        friendship: Friendship,
        current_user_id: int,
    ) -> None:
        """Criar notificação de aceitação quando a solicitação já existia (condição de corrida)."""
        addressee = await self.user_repo.get_by_id(current_user_id)
        addressee_username = addressee.username if addressee else str(current_user_id)
        await self._create_friend_request_accepted_notification(
            recipient_id=friendship.requester_id,
            actor_id=current_user_id,
            friendship_id=friendship.id,
            addressee_username=addressee_username,
        )

    async def _mark_friend_request_notification_read(
        self,
        friendship_id: int,
        recipient_id: int,
    ) -> None:
        """Marca como lida a notificação de pedido de amizade do destinatário."""
        try:
            existing_notif = await self.notification_repo.get_by_event_source(
                event_source_type="friend_request",
                event_source_id=str(friendship_id),
            )
            if existing_notif and existing_notif.recipient_id == recipient_id:
                await self.notification_repo.mark_as_read(existing_notif.id, recipient_id)
        except Exception:
            pass

    async def _emit_friend_request_accepted(
        self,
        friendship: Friendship,
        addressee_username: str,
    ) -> None:
        """Avisa o remetente, em tempo real, que o pedido foi aceito."""
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "friend_request_accepted",
                    "data": {
                        "friendship_id": friendship.id,
                        "requester_id": friendship.requester_id,
                        "addressee_id": friendship.addressee_id,
                        "addressee_username": addressee_username,
                    },
                },
                to=f"user:{friendship.requester_id}",
            )
            await self._emit_unread_count(friendship.requester_id)
        except Exception:
            pass

    async def _emit_unread_count(self, user_id: int) -> None:
        """Atualiza o contador de notificações não lidas do usuário em tempo real."""
        try:
            unread = await self.notification_repo.get_unread_count(user_id)
            await sio.emit(
                "notification:unread_count",
                {"count": unread},
                to=f"user:{user_id}",
            )
        except Exception:
            pass

    async def get_status_between(self, current_user_id: int, other_user_id: int) -> FriendshipStatus:
        """Consultar estado da amizade entre dois usuários."""
        friendship = await self.friendship_repo.get_by_canonical_pair(current_user_id, other_user_id)
        if not friendship:
            return FriendshipStatus(
                user_id=current_user_id,
                status="none",
            )

        if friendship.status == "accepted":
            return FriendshipStatus(
                user_id=current_user_id,
                status="accepted",
                friendship_id=friendship.id,
                requester_id=friendship.requester_id,
                addressee_id=friendship.addressee_id,
            )

        if friendship.requester_id == current_user_id:
            return FriendshipStatus(
                user_id=current_user_id,
                status="pending_sent",
                friendship_id=friendship.id,
                requester_id=friendship.requester_id,
                addressee_id=friendship.addressee_id,
            )
        else:
            return FriendshipStatus(
                user_id=current_user_id,
                status="pending_received",
                friendship_id=friendship.id,
                requester_id=friendship.requester_id,
                addressee_id=friendship.addressee_id,
            )

    async def are_friends(self, user1_id: int, user2_id: int) -> bool:
        """Verificar se dois usuários são amigos (status accepted)."""
        return await self.friendship_repo.are_friends(user1_id, user2_id)
