from datetime import UTC, datetime
from fastapi import HTTPException, status
from sqlmodel import select, delete
import uuid

from app.models.channel import Channel, ChannelCategory
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.group import Group, GroupMember
from app.repository.channel import ChannelRepository
from app.repository.channel_category import ChannelCategoryRepository
from app.repository.conversation import ConversationRepository
from app.repository.group import GroupMemberRepository
from app.models.user import User
from app.schemas.channel import ChannelCreate, ChannelRead, ChannelUpdate
from app.socketio_server import sio


class ChannelService:

    def __init__(
        self,
        session,
        channel_repo: ChannelRepository | None = None,
        category_repo: ChannelCategoryRepository | None = None,
        conversation_repo: ConversationRepository | None = None,
        member_repo: GroupMemberRepository | None = None,
    ) -> None:
        self.session = session
        self.channel_repo = channel_repo or ChannelRepository(session)
        self.category_repo = category_repo or ChannelCategoryRepository(session)
        self.conversation_repo = conversation_repo or ConversationRepository(session)
        self.member_repo = member_repo or GroupMemberRepository(session)

    # ------------------------------------------------------------------
    # Helpers internos de autorização
    # ------------------------------------------------------------------

    async def _get_group_or_404(self, group_id) -> Group:
        statement = select(Group).where(Group.id == group_id)
        result = await self.session.exec(statement)
        group = result.first()
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Grupo não encontrado",
            )
        return group

    async def _require_membership(self, group_id, user_id: int) -> GroupMember:
        member = await self.member_repo.get_by_group_and_user(group_id, user_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você não é membro deste grupo",
            )
        return member

    async def _require_owner(self, group_id, user_id: int) -> GroupMember:
        member = await self._require_membership(group_id, user_id)
        if member.role != "OWNER":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o proprietário pode executar esta ação",
            )
        return member

    async def _get_channel_or_404(self, channel_id) -> Channel:
        channel = await self.channel_repo.get_by_id(channel_id)
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Canal não encontrado",
            )
        return channel

    async def _require_channel_access(self, channel_id, user_id: int) -> Channel:
        """Verifica que o usuário é membro do grupo ao qual o canal pertence."""
        channel = await self._get_channel_or_404(channel_id)
        await self._require_membership(channel.group_id, user_id)
        return channel

    async def _get_category_or_404(self, category_id) -> ChannelCategory:
        category = await self.category_repo.get_by_id(category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Categoria não encontrada",
            )
        return category

    async def _require_category_access(self, category_id, user_id: int) -> ChannelCategory:
        """Verifica que o usuário é membro do grupo ao qual a categoria pertence."""
        category = await self._get_category_or_404(category_id)
        await self._require_membership(category.group_id, user_id)
        return category

    async def _validate_category_belongs_to_group(self, category_id, group_id) -> None:
        """Valida que a categoria pertence ao grupo especificado."""
        category = await self.category_repo.get_by_id(category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Categoria não encontrada",
            )
        if category.group_id != group_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A categoria não pertence a este grupo",
            )

    # ------------------------------------------------------------------
    # Canais
    # ------------------------------------------------------------------

    async def list_channels(self, group_id, current_user: User) -> list[ChannelRead]:
        """Listar canais de um grupo (apenas membros)."""
        group = await self._get_group_or_404(group_id)
        await self._require_membership(group_id, current_user.id)
        channels = await self.channel_repo.list_by_group(group_id)
        return [
            ChannelRead(
                id=c.id,
                group_id=c.group_id,
                conversation_id=c.conversation_id,
                name=c.name,
                topic=c.topic,
                is_default=c.is_default,
                created_by=c.created_by,
                created_at=str(c.created_at) if c.created_at else "",
                category_id=c.category_id,
                order=c.order,
            )
            for c in channels
        ]

    async def get_channel(self, channel_id, current_user: User) -> ChannelRead:
        """Obter detalhes de um canal (apenas membros do grupo)."""
        channel = await self._require_channel_access(channel_id, current_user.id)
        return ChannelRead(
            id=channel.id,
            group_id=channel.group_id,
            conversation_id=channel.conversation_id,
            name=channel.name,
            topic=channel.topic,
            is_default=channel.is_default,
            created_by=channel.created_by,
            created_at=str(channel.created_at) if channel.created_at else "",
            category_id=channel.category_id,
            order=channel.order,
        )

    async def create_channel(
        self, group_id, current_user: User, data: ChannelCreate
    ) -> ChannelRead:
        """Criar um novo canal no grupo (apenas OWNER).

        Executa em uma única transação:
        1. Cria a Conversation vinculada ao grupo
        2. Busca os membros atuais do grupo
        3. Cria ConversationParticipants para cada membro
        4. Cria o Channel vinculado à Conversation
        """
        group = await self._get_group_or_404(group_id)
        await self._require_owner(group_id, current_user.id)

        # Validar categoria se fornecida
        if data.category_id is not None:
            await self._validate_category_belongs_to_group(data.category_id, group_id)

        # Verificar nome duplicado dentro do grupo
        existing = await self.channel_repo.list_by_group(group_id)
        if any(c.name == data.name for c in existing):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Já existe um canal com este nome neste grupo",
            )

        try:
            # 1. Criar a Conversation vinculada ao grupo
            conversation = Conversation(group_id=group_id)
            self.session.add(conversation)
            await self.session.flush()
            await self.session.refresh(conversation)

            # 2. Buscar membros atuais do grupo
            members = await self.member_repo.list_members(group_id)

            # 3. Criar ConversationParticipants para cada membro
            for member in members:
                participant = ConversationParticipant(
                    user_id=member.user_id,
                    conversation_id=conversation.id,
                )
                self.session.add(participant)

            # 4. Criar o Channel vinculado à Conversation
            channel = Channel(
                group_id=group_id,
                conversation_id=conversation.id,
                name=data.name,
                topic=data.topic,
                created_by=current_user.id,
                is_default=data.is_default,
                category_id=data.category_id,
                order=data.order,
            )
            self.session.add(channel)

            await self.session.commit()
            await self.session.refresh(channel)
            await self.session.refresh(conversation)

        except Exception:
            await self.session.rollback()
            raise

        return ChannelRead(
            id=channel.id,
            group_id=channel.group_id,
            conversation_id=channel.conversation_id,
            name=channel.name,
            topic=channel.topic,
            is_default=channel.is_default,
            created_by=channel.created_by,
            created_at=str(channel.created_at) if channel.created_at else "",
            category_id=channel.category_id,
            order=channel.order,
        )

    async def update_channel(
        self, channel_id, current_user: User, data: ChannelUpdate
    ) -> ChannelRead:
        """Atualizar nome, tópico e categoria de um canal (apenas OWNER).

        O canal padrão ("geral") não pode ser renomeado.
        Apenas campos fornecidos são atualizados (semântica PATCH).
        """
        channel = await self._require_channel_access(channel_id, current_user.id)
        group = await self._get_group_or_404(channel.group_id)
        await self._require_owner(channel.group_id, current_user.id)

        if channel.is_default:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="O canal padrão não pode ser renomeado",
            )

        # Validar nova categoria se fornecida
        if data.category_id is not None:
            await self._validate_category_belongs_to_group(data.category_id, channel.group_id)

        # Verificar nome duplicado dentro do grupo (excluindo o próprio canal)
        if data.name is not None:
            existing = await self.channel_repo.list_by_group(channel.group_id)
            if any(c.id != channel.id and c.name == data.name for c in existing):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Já existe um canal com este nome neste grupo",
                )
            channel.name = data.name

        if data.topic is not None:
            channel.topic = data.topic

        if data.category_id is not None:
            channel.category_id = data.category_id

        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)

        return ChannelRead(
            id=channel.id,
            group_id=channel.group_id,
            conversation_id=channel.conversation_id,
            name=channel.name,
            topic=channel.topic,
            is_default=channel.is_default,
            created_by=channel.created_by,
            created_at=str(channel.created_at) if channel.created_at else "",
            category_id=channel.category_id,
            order=channel.order,
        )

    async def move_channel(
        self, channel_id, category_id: uuid.UUID | None, current_user: User
    ) -> ChannelRead:
        """Mover um canal para outra categoria (ou remover da categoria).

        Apenas OWNER pode mover canais. A categoria deve pertencer ao mesmo grupo.
        """
        channel = await self._require_channel_access(channel_id, current_user.id)
        group = await self._get_group_or_404(channel.group_id)
        await self._require_owner(channel.group_id, current_user.id)

        if channel.is_default:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="O canal padrão não pode ser movido",
            )

        if category_id is not None:
            await self._validate_category_belongs_to_group(category_id, channel.group_id)

        channel.category_id = category_id
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)

        return ChannelRead(
            id=channel.id,
            group_id=channel.group_id,
            conversation_id=channel.conversation_id,
            name=channel.name,
            topic=channel.topic,
            is_default=channel.is_default,
            created_by=channel.created_by,
            created_at=str(channel.created_at) if channel.created_at else "",
            category_id=channel.category_id,
            order=channel.order,
        )

    async def delete_channel(self, channel_id, current_user: User) -> None:
        """Excluir um canal (apenas OWNER).

        Estratégia segura: apenas remove o registro do Channel. A Conversation
        associada e suas mensagens são preservadas, evitando perda de dados
        históricas. O canal deixa de ser listado, mas a conversa permanece no
        banco como órfã do ponto de vista do canal.
        """
        channel = await self._require_channel_access(channel_id, current_user.id)
        group = await self._get_group_or_404(channel.group_id)
        await self._require_owner(channel.group_id, current_user.id)

        if channel.is_default:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="O canal padrão não pode ser excluído",
            )

        await self.channel_repo.delete(channel)
