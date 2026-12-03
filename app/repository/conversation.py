from sqlmodel import select, func, and_
from sqlalchemy.exc import IntegrityError

from app.database.database import get_session
from app.models.user import User
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.message import Message
from app.repository.user import UserRepository
import logging

logger = logging.getLogger(__name__)


class ConversationRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def create_conversation(self, user1_id: int, user2_id: int) -> Conversation | None:
        """Criar uma conversa privada entre dois usuários.

        Verifica se já existe conversa privada (DM) entre esses usuários.
        Se não existir, cria uma nova conversa e adiciona ambos como participantes.

        A busca por conversa existente considera apenas conversas privadas
        (group_id IS NULL) com exatamente dois participantes, evitando
        confundir com conversas de grupo onde ambos participam.
        """
        # Verificar se algum dos usuários existe
        user_repo = UserRepository(self.session)
        user1 = await user_repo.get_by_id(user1_id)
        user2 = await user_repo.get_by_id(user2_id)

        if not user1 or not user2:
            logger.warning(
                "[CONVERSATION_CREATE] user not found: user1_id=%s user2_id=%s",
                user1_id, user2_id,
            )
            return None

        # Impedir conversa consigo mesmo
        if user1_id == user2_id:
            logger.warning(
                "[CONVERSATION_CREATE] self conversation attempted: user_id=%s",
                user1_id,
            )
            return None

        # Verificar se já existe conversa privada entre esses dois usuários.
        # Apenas conversas privadas (sem grupo) com exatamente dois participantes.
        existing = await self.get_existing_conversation_between(user1_id, user2_id)
        if existing:
            logger.info(
                "[CONVERSATION_CREATE] existing DM found: user1_id=%s user2_id=%s conversation_id=%s dm_pair_key=%s",
                user1_id, user2_id, existing.id, existing.dm_pair_key,
            )
            return existing

        # Verificar dm_pair_key como deduplicação adicional
        pair_key = f"{min(user1_id, user2_id)}:{max(user1_id, user2_id)}"
        existing_by_key = await self.session.exec(
            select(Conversation).where(
                Conversation.dm_pair_key == pair_key,
                Conversation.group_id.is_(None),
            )
        )
        existing_by_key_conv = existing_by_key.first()
        if existing_by_key_conv:
            logger.info(
                "[CONVERSATION_CREATE] existing DM found by dm_pair_key: user1_id=%s user2_id=%s conversation_id=%s dm_pair_key=%s",
                user1_id, user2_id, existing_by_key_conv.id, pair_key,
            )
            return existing_by_key_conv

        # Criar nova conversa e participantes de forma atômica
        logger.info(
            "[CONVERSATION_CREATE] creating new DM: user1_id=%s user2_id=%s dm_pair_key=%s",
            user1_id, user2_id, pair_key,
        )
        new_conversation = Conversation(dm_pair_key=pair_key)
        self.session.add(new_conversation)
        try:
            await self.session.flush()
        except IntegrityError:
            # Race condition: outra requisição criou a DM concorrentemente.
            # O índice único parcial em dm_pair_key garante integridade.
            await self.session.rollback()
            logger.info(
                "[CONVERSATION_CREATE] race condition detected, fetching existing DM: user1_id=%s user2_id=%s dm_pair_key=%s",
                user1_id, user2_id, pair_key,
            )
            existing = await self.get_existing_conversation_between(user1_id, user2_id)
            if existing:
                return existing
            raise

        participant1 = ConversationParticipant(
            user_id=user1_id,
            conversation_id=new_conversation.id
        )
        participant2 = ConversationParticipant(
            user_id=user2_id,
            conversation_id=new_conversation.id
        )
        self.session.add(participant1)
        self.session.add(participant2)
        await self.session.commit()
        await self.session.refresh(new_conversation)

        return new_conversation

    async def get_user_conversations(self, user_id: int) -> list[Conversation]:
        """Retornar todas as conversas das quais o usuário participa."""
        statement = select(ConversationParticipant).where(
            ConversationParticipant.user_id == user_id
        )
        result = await self.session.exec(statement)
        participants = result.all()

        # Coletar IDs das conversas
        conv_ids = [p.conversation_id for p in participants]

        if not conv_ids:
            return []

        # Buscar detalhes das conversas
        conversations = []
        for conv_id in set(conv_ids):
            stmt = select(Conversation).where(Conversation.id == conv_id)
            result = await self.session.exec(stmt)
            conv = result.first()
            if conv:
                conversations.append(conv)

        return conversations

    async def get_user_conversations_with_last_message(
        self, user_id: int
    ) -> list[dict]:
        """Retornar conversas do usuário ordenadas por última atividade.

        Cada item é um dicionário com:
          - conversation: Conversation
          - last_message_content: str | None
          - last_message_created_at: datetime | None
          - last_message_sender_id: int | None
        Usa window function para evitar consultas N+1.
        """
        # Mensagens ranqueadas por conversa (rn = 1 => mensagem mais recente)
        ranked_msg = (
            select(
                Message,
                func.row_number().over(
                    partition_by=Message.conversation_id,
                    order_by=Message.created_at.desc(),
                ).label("rn"),
            )
            .subquery()
        )

        stmt = (
            select(
                Conversation,
                ranked_msg.c.content.label("last_message_content"),
                ranked_msg.c.created_at.label("last_message_created_at"),
                ranked_msg.c.sender_id.label("last_message_sender_id"),
            )
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == Conversation.id,
            )
            .outerjoin(
                ranked_msg,
                and_(
                    ranked_msg.c.conversation_id == Conversation.id,
                    ranked_msg.c.rn == 1,
                ),
            )
            .where(ConversationParticipant.user_id == user_id)
            .order_by(
                ranked_msg.c.created_at.is_(None),
                ranked_msg.c.created_at.desc(),
                Conversation.id.desc(),
            )
        )

        result = await self.session.exec(stmt)
        rows = result.all()

        return [
            {
                "conversation": row[0],
                "last_message_content": row[1],
                "last_message_created_at": row[2],
                "last_message_sender_id": row[3],
            }
            for row in rows
        ]

    async def get_conversation(self, conversation_id: int) -> Conversation | None:
        """Retornar uma conversa pelo ID."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        result = await self.session.exec(stmt)
        return result.first()

    async def check_participation(self, conversation_id: int, user_id: int) -> bool:
        """Verificar se um usuário participa de uma conversa."""
        stmt = select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id
        )
        result = await self.session.exec(stmt)
        return result.first() is not None

    async def get_participants(self, conversation_id: int) -> list[ConversationParticipant]:
        """Retornar todos os participantes de uma conversa."""
        stmt = select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id
        )
        result = await self.session.exec(stmt)
        return result.all()

    async def get_existing_conversation_between(self, user1_id: int, user2_id: int) -> Conversation | None:
        """Buscar conversa privada existente entre dois usuários (em qualquer ordem).

        Retorna apenas conversas privadas (group_id IS NULL) onde ambos os
        usuários são participantes. Independente da ordem dos IDs.
        """
        logger.debug(
            "[CONVERSATION_GET_EXISTING] user1_id=%s user2_id=%s",
            user1_id, user2_id,
        )
        # Buscar conversas onde user1 é participante
        stmt = select(ConversationParticipant).join(
            Conversation,
            Conversation.id == ConversationParticipant.conversation_id,
        ).where(
            ConversationParticipant.user_id == user1_id,
            Conversation.group_id.is_(None),
        )
        result = await self.session.exec(stmt)
        participants_user1 = result.all()

        logger.debug(
            "[CONVERSATION_GET_EXISTING] user1_id=%s private_conversations_found=%d",
            user1_id, len(participants_user1),
        )

        for p in participants_user1:
            # Verificar se user2 também é participante dessa mesma conversa privada
            stmt2 = select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == p.conversation_id,
                ConversationParticipant.user_id == user2_id
            )
            result2 = await self.session.exec(stmt2)
            if result2.first():
                # Encontramos a conversa privada, agora pegar a Conversation
                conv_stmt = select(Conversation).where(Conversation.id == p.conversation_id)
                conv_result = await self.session.exec(conv_stmt)
                conv = conv_result.first()
                logger.info(
                    "[CONVERSATION_GET_EXISTING] found DM: user1_id=%s user2_id=%s conversation_id=%s dm_pair_key=%s group_id=%s",
                    user1_id, user2_id, conv.id, conv.dm_pair_key, conv.group_id,
                )
                return conv

        logger.debug(
            "[CONVERSATION_GET_EXISTING] no DM found: user1_id=%s user2_id=%s",
            user1_id, user2_id,
        )
        return None