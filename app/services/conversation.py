from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.models.message import Message
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.user import User
from app.repository.conversation import ConversationRepository
from app.repository.user import UserRepository
from app.repository.friendship import FriendshipRepository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationDetailRead,
    ConversationParticipantRead,
)
from app.schemas.message import MessageRead


class ConversationService:
    def __init__(self, session, friendship_repo: FriendshipRepository | None = None) -> None:
        self.repository = ConversationRepository(session)
        self.friendship_repo = friendship_repo or FriendshipRepository(session)

    async def _get_other_username(
        self,
        current_user_id: int,
        conversation_id: int,
    ) -> str | None:
        """Obter o username do outro participante de uma conversa."""
        participants = await self.repository.get_participants(conversation_id)
        user_repo = UserRepository(self.repository.session)
        for p in participants:
            if p.user_id != current_user_id:
                user = await user_repo.get_by_id(p.user_id)
                if user:
                    return user.username
        return None

    async def create_private_conversation(
        self,
        current_user: User,
        recipient_id: int | None = None,
        recipient_username: str | None = None,
    ) -> ConversationRead:
        """Criar uma conversa privada entre o usuário atual e o destinatário."""
        if recipient_id is not None and recipient_username is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe apenas recipient_id ou recipient_username, não ambos",
            )
        if recipient_id is None and not recipient_username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe recipient_id ou recipient_username",
            )

        target_id = recipient_id

        if target_id is None and recipient_username:
            user_repo = UserRepository(self.repository.session)
            target_user = await user_repo.get_by_username(recipient_username.strip())
            if not target_user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Usuário destinatário não encontrado",
                )
            target_id = target_user.id

        if target_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe recipient_id ou recipient_username",
            )

        # Verificar se o usuário destinatário existe (quando recipient_id é fornecido diretamente)
        if recipient_id is not None:
            target_user = await self.repository.session.get(User, target_id)
            if not target_user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Usuário destinatário não encontrado",
                )

        if current_user.id == target_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível criar conversa consigo mesmo",
            )

        # Validar amizade: apenas amigos podem iniciar conversas privadas
        are_friends = await self.friendship_repo.are_friends(current_user.id, target_id)
        if not are_friends:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas amigos podem iniciar conversas privadas",
            )

        conversation = await self.repository.create_conversation(
            current_user.id, target_id
        )

        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário destinatário não encontrado ou erro ao criar conversa",
            )

        participants = await self.repository.get_participants(conversation.id)

        participant_reads = []
        for p in participants:
            participant_reads.append(
                ConversationParticipantRead(
                    user_id=p.user_id,
                    joined_at=str(p.joined_at) if p.joined_at else "",
                )
            )

        other_username = await self._get_other_username(
            current_user.id, conversation.id
        )

        return ConversationRead(
            id=conversation.id,
            created_at=str(conversation.created_at) if conversation.created_at else "",
            participants=participant_reads,
            other_username=other_username,
        )

    async def list_user_conversations(
        self,
        current_user: User,
    ) -> list[ConversationRead]:
        """Listar conversas do usuário autenticado, ordenadas por última atividade.

        Retorna tanto conversas privadas (DMs) quanto conversas de grupo.
        Para conversas de grupo (group_id definido), other_user_id é None
        para evitar que apareçam como DMs na lista de conversas privadas.
        """
        conversations_data = await self.repository.get_user_conversations_with_last_message(
            current_user.id
        )

        result = []
        for conv_data in conversations_data:
            conversation = conv_data["conversation"]
            participants = await self.repository.get_participants(conversation.id)
            participant_reads = []
            other_user_id = None
            other_username = None
            # Apenas definir other_user_id para conversas privadas (sem grupo)
            # Conversas de grupo são listadas na tela de grupos, não como DMs
            if conversation.group_id is None:
                for p in participants:
                    participant_reads.append(
                        ConversationParticipantRead(
                            user_id=p.user_id,
                            joined_at=str(p.joined_at) if p.joined_at else "",
                        )
                    )
                    if p.user_id != current_user.id:
                        other_user_id = p.user_id
                        user = await self.repository.session.get(User, p.user_id)
                        if user:
                            other_username = user.username
            else:
                for p in participants:
                    participant_reads.append(
                        ConversationParticipantRead(
                            user_id=p.user_id,
                            joined_at=str(p.joined_at) if p.joined_at else "",
                        )
                    )

            last_message_created_at = conv_data["last_message_created_at"]
            last_message_content = conv_data["last_message_content"]
            last_message_sender_id = conv_data["last_message_sender_id"]

            result.append(
                ConversationRead(
                    id=conversation.id,
                    created_at=str(conversation.created_at) if conversation.created_at else "",
                    participants=participant_reads,
                    other_username=other_username,
                    other_user_id=other_user_id,
                    group_id=str(conversation.group_id) if conversation.group_id else None,
                    last_message_content=last_message_content,
                    last_message_created_at=str(last_message_created_at) if last_message_created_at else "",
                    last_message_sender_id=last_message_sender_id,
                )
            )

        return result

    async def get_conversation_details(
        self,
        conversation_id: int,
        current_user: User,
    ) -> ConversationDetailRead:
        """Obter detalhes de uma conversa."""
        conversation = await self.repository.get_conversation(conversation_id)
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversa não encontrada",
            )

        is_participant = await self.repository.check_participation(
            conversation_id, current_user.id
        )
        if not is_participant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não é participante desta conversa",
            )

        participants = await self.repository.get_participants(conversation.id)
        participant_reads = []
        for p in participants:
            participant_reads.append(
                ConversationParticipantRead(
                    user_id=p.user_id,
                    joined_at=str(p.joined_at) if p.joined_at else "",
                )
            )

        return ConversationDetailRead(
            id=conversation.id,
            created_at=str(conversation.created_at) if conversation.created_at else "",
            participants=participant_reads,
            other_username=await self._get_other_username(
                current_user.id, conversation.id
            ),
        )

    async def get_existing_conversation(
        self,
        current_user: User,
        other_user_id: int,
    ) -> ConversationDetailRead | None:
        """Buscar conversa existente entre o usuário atual e outro usuário."""
        conversation = await self.repository.get_existing_conversation_between(
            current_user.id, other_user_id
        )
        if not conversation:
            return None

        is_participant = await self.repository.check_participation(
            conversation.id, current_user.id
        )
        if not is_participant:
            return None

        participants = await self.repository.get_participants(conversation.id)
        participant_reads = []
        for p in participants:
            participant_reads.append(
                ConversationParticipantRead(
                    user_id=p.user_id,
                    joined_at=str(p.joined_at) if p.joined_at else "",
                )
            )

        return ConversationDetailRead(
            id=conversation.id,
            created_at=str(conversation.created_at) if conversation.created_at else "",
            participants=participant_reads,
            other_username=await self._get_other_username(
                current_user.id, conversation.id
            ),
        )

    async def _find_message_by_client_request_id(
        self, client_request_id: str
    ) -> Message | None:
        stmt = select(Message).where(Message.client_request_id == client_request_id)
        result = await self.repository.session.exec(stmt)
        return result.first()

    async def _existing_message_read(
        self,
        existing: Message,
        current_user: User,
        conversation_id: int,
    ) -> MessageRead:
        if (
            existing.sender_id != current_user.id
            or existing.conversation_id != conversation_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chave de idempotência já utilizada em outra conversa ou por outro usuário",
            )

        reply_to_content = None
        reply_to_sender_id = None
        reply_to_sender_name = None
        if existing.reply_to_id is not None:
            reply_message = await self.repository.session.get(
                Message, existing.reply_to_id
            )
            if reply_message is not None:
                reply_to_content = reply_message.content
                reply_to_sender_id = reply_message.sender_id
                if reply_to_sender_id is not None:
                    reply_sender = await self.repository.session.get(
                        User, reply_to_sender_id
                    )
                    if reply_sender is not None:
                        reply_to_sender_name = (
                            reply_sender.display_name or reply_sender.username
                        )

        return MessageRead(
            id=existing.id,
            sender_id=existing.sender_id,
            conversation_id=existing.conversation_id,
            content=existing.content,
            created_at=str(existing.created_at) if existing.created_at else "",
            sender_name=current_user.display_name or current_user.username,
            sender_avatar_url=current_user.avatar_url,
            reply_to_id=existing.reply_to_id,
            reply_to_content=reply_to_content,
            reply_to_sender_id=reply_to_sender_id,
            reply_to_sender_name=reply_to_sender_name,
            is_deleted=existing.is_deleted,
            deleted_at=str(existing.deleted_at) if existing.deleted_at else None,
        )

    async def send_message(
        self,
        current_user: User,
        conversation_id: int,
        content: str,
        reply_to_id: int | None = None,
        client_request_id: str | None = None,
    ) -> MessageRead:
        """Enviar uma mensagem em uma conversa (compatibilidade)."""
        message, _ = await self.send_message_with_status(
            current_user=current_user,
            conversation_id=conversation_id,
            content=content,
            reply_to_id=reply_to_id,
            client_request_id=client_request_id,
        )
        return message

    async def send_message_with_status(
        self,
        current_user: User,
        conversation_id: int,
        content: str,
        reply_to_id: int | None = None,
        client_request_id: str | None = None,
    ) -> tuple[MessageRead, bool]:
        """Enviar uma mensagem e indicar se ela foi criada agora.

        O segundo item do retorno é ``False`` quando a mensagem já existia
        para o mesmo ``client_request_id`` (reenvio idempotente).
        """
        if not content or not content.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Message content cannot be empty or whitespace-only",
            )

        content = content.strip()

        if client_request_id:
            existing = await self._find_message_by_client_request_id(client_request_id)
            if existing is not None:
                return (
                    await self._existing_message_read(
                        existing, current_user, conversation_id
                    ),
                    False,
                )

        is_participant = await self.repository.check_participation(
            conversation_id, current_user.id
        )
        if not is_participant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não é participante desta conversa",
            )

        # Verificar se é uma conversa de grupo (tem group_id) ou privada
        conversation = await self.repository.get_conversation(conversation_id)
        is_group_conversation = conversation is not None and conversation.group_id is not None

        # Bloquear acesso a conversas órfãs de grupo (sem Channel vinculado)
        if is_group_conversation:
            from app.models.channel import Channel

            channel_statement = select(Channel).where(
                Channel.conversation_id == conversation_id
            )
            channel_result = await self.repository.session.exec(channel_statement)
            channel = channel_result.first()
            if channel is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Esta conversa não está mais disponível.",
                )

        # Validar amizade: apenas amigos podem enviar mensagens privadas (DMs)
        # Conversas de grupo não exigem amizade entre os membros
        if not is_group_conversation:
            participants = await self.repository.get_participants(conversation_id)
            other_user_id = None
            for p in participants:
                if p.user_id != current_user.id:
                    other_user_id = p.user_id
                    break

            if other_user_id is not None:
                are_friends = await self.friendship_repo.are_friends(current_user.id, other_user_id)
                if not are_friends:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Apenas amigos podem enviar mensagens privadas",
                    )

        # Validar reply_to_id: mensagem original deve existir e pertencer à mesma conversa
        reply_to_content = None
        reply_to_sender_id = None
        reply_to_sender_name = None
        if reply_to_id is not None:
            from sqlmodel import select as _select
            reply_stmt = _select(Message).where(Message.id == reply_to_id)
            reply_result = await self.repository.session.exec(reply_stmt)
            reply_message = reply_result.first()
            if reply_message is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Mensagem original não encontrada",
                )
            if reply_message.conversation_id != conversation_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Não é possível responder a uma mensagem de outra conversa",
                )
            reply_to_content = reply_message.content
            reply_to_sender_id = reply_message.sender_id
            if reply_to_sender_id is not None:
                sender = await self.repository.session.get(User, reply_to_sender_id)
                if sender:
                    reply_to_sender_name = sender.display_name or sender.username

        message = Message(
            sender_id=current_user.id,
            conversation_id=conversation_id,
            content=content,
            reply_to_id=reply_to_id,
            client_request_id=client_request_id,
        )
        self.repository.session.add(message)
        try:
            await self.repository.session.commit()
        except IntegrityError:
            # Duas requisições simultâneas com a mesma chave: o índice único
            # garante que apenas uma inserção vence. A outra reaproveita a
            # mensagem já gravada em vez de devolver erro 500.
            await self.repository.session.rollback()
            if client_request_id:
                existing = await self._find_message_by_client_request_id(
                    client_request_id
                )
                if existing is not None:
                    return (
                        await self._existing_message_read(
                            existing, current_user, conversation_id
                        ),
                        False,
                    )
            raise
        await self.repository.session.refresh(message)

        return MessageRead(
            id=message.id,
            sender_id=message.sender_id,
            conversation_id=message.conversation_id,
            content=message.content,
            created_at=str(message.created_at) if message.created_at else "",
            sender_name=current_user.display_name or current_user.username,
            sender_avatar_url=current_user.avatar_url,
            reply_to_id=message.reply_to_id,
            reply_to_content=reply_to_content,
            reply_to_sender_id=reply_to_sender_id,
            reply_to_sender_name=reply_to_sender_name,
        ), True

    async def list_messages(
        self,
        conversation_id: int,
        current_user: User,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MessageRead]:
        """Listar mensagens de uma conversa com paginação."""
        is_participant = await self.repository.check_participation(
            conversation_id, current_user.id
        )
        if not is_participant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não é participante desta conversa",
            )

        # Bloquear acesso a conversas órfãs de grupo (sem Channel vinculado)
        conversation = await self.repository.get_conversation(conversation_id)
        if conversation is not None and conversation.group_id is not None:
            from app.models.channel import Channel

            channel_statement = select(Channel).where(
                Channel.conversation_id == conversation_id
            )
            channel_result = await self.repository.session.exec(channel_statement)
            channel = channel_result.first()
            if channel is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Esta conversa não está mais disponível.",
                )

        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.repository.session.exec(statement)
        messages = result.all()

        # Carregar dados das mensagens referenciadas (reply_to)
        reply_lookup: dict[int, tuple[str, int | None, str | None]] = {}
        reply_ids = [m.reply_to_id for m in messages if m.reply_to_id is not None]
        if reply_ids:
            reply_stmt = select(Message).where(Message.id.in_(reply_ids))
            reply_result = await self.repository.session.exec(reply_stmt)
            reply_messages = {rm.id: rm for rm in reply_result.all()}
            for reply_id in reply_ids:
                rm = reply_messages.get(reply_id)
                if rm:
                    sender_name = None
                    if rm.sender_id is not None:
                        sender = await self.repository.session.get(User, rm.sender_id)
                        if sender:
                            sender_name = sender.display_name or sender.username
                    reply_lookup[reply_id] = (rm.content, rm.sender_id, sender_name)

        # Carregar dados do remetente de cada mensagem
        sender_lookup: dict[int, tuple[str, str | None]] = {}
        sender_ids = list({m.sender_id for m in messages})
        if sender_ids:
            sender_stmt = select(User).where(User.id.in_(sender_ids))
            sender_result = await self.repository.session.exec(sender_stmt)
            for s in sender_result.all():
                sender_lookup[s.id] = (s.display_name or s.username, s.avatar_url)

        return [
            MessageRead(
                id=m.id,
                sender_id=m.sender_id,
                conversation_id=m.conversation_id,
                content=None if m.is_deleted else m.content,
                created_at=str(m.created_at) if m.created_at else "",
                sender_name=sender_lookup.get(m.sender_id, (None, None))[0],
                sender_avatar_url=sender_lookup.get(m.sender_id, (None, None))[1],
                reply_to_id=m.reply_to_id,
                reply_to_content=reply_lookup.get(m.reply_to_id, (None, None, None))[0]
                if m.reply_to_id
                else None,
                reply_to_sender_id=reply_lookup.get(m.reply_to_id, (None, None, None))[1]
                if m.reply_to_id
                else None,
                reply_to_sender_name=reply_lookup.get(m.reply_to_id, (None, None, None))[2]
                if m.reply_to_id
                else None,
                is_deleted=m.is_deleted,
                deleted_at=str(m.deleted_at) if m.deleted_at else None,
            )
            for m in messages
        ]

    async def delete_message(
        self,
        current_user: User,
        conversation_id: int,
        message_id: int,
    ) -> MessageRead:
        """Excluir logicamente uma mensagem própria dentro do prazo de 60 segundos.

        Regras de negócio:
        1. A mensagem deve existir.
        2. Deve pertencer ao usuário autenticado.
        3. Não deve já ter sido excluída.
        4. O prazo de 60 segundos após o envio não pode ter expirado.
        """
        from datetime import UTC, datetime
        from sqlmodel import select

        # Verificar participação na conversa
        is_participant = await self.repository.check_participation(
            conversation_id, current_user.id
        )
        if not is_participant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não é participante desta conversa",
            )

        # Buscar a mensagem
        stmt = select(Message).where(Message.id == message_id)
        result = await self.repository.session.exec(stmt)
        message = result.first()

        if message is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mensagem não encontrada",
            )

        # Verificar se pertence à conversa
        if message.conversation_id != conversation_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mensagem não encontrada nesta conversa",
            )

        # Verificar se pertence ao usuário autenticado
        if message.sender_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você só pode excluir suas próprias mensagens",
            )

        # Verificar se já foi excluída
        if message.is_deleted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mensagem já foi excluída",
            )

        # Verificar prazo de 60 segundos
        now = datetime.now(UTC)
        created_at = message.created_at
        if created_at.tzinfo is None:
            from datetime import timezone

            created_at = created_at.replace(tzinfo=timezone.utc)
        elapsed_seconds = (now - created_at).total_seconds()
        if elapsed_seconds > 60:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Prazo de 60 segundos para exclusão expirou",
            )

        # Exclusão lógica
        message.is_deleted = True
        message.deleted_at = now
        self.repository.session.add(message)
        await self.repository.session.commit()
        await self.repository.session.refresh(message)

        return MessageRead(
            id=message.id,
            sender_id=message.sender_id,
            conversation_id=message.conversation_id,
            content=None,
            created_at=str(message.created_at) if message.created_at else "",
            sender_name=current_user.display_name or current_user.username,
            sender_avatar_url=current_user.avatar_url,
            reply_to_id=message.reply_to_id,
            reply_to_content=None,
            reply_to_sender_id=None,
            reply_to_sender_name=None,
            is_deleted=message.is_deleted,
            deleted_at=str(message.deleted_at) if message.deleted_at else None,
        )
