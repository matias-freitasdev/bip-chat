import pytest
import uuid
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from fastapi import HTTPException

from app.models.channel import Channel
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.group import Group, GroupMember
from app.models.user import User
from app.services.channel import ChannelService
from app.repository.channel import ChannelRepository
from app.repository.conversation import ConversationRepository
from app.repository.group import GroupMemberRepository
from app.schemas.channel import ChannelCreate, ChannelUpdate
from tests.conftest import test_session

pytestmark = pytest.mark.asyncio


class _ChannelSetup:
    """Helper para criar grupo, owner e membro comum."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_user(self, username: str, email: str) -> User:
        user = User(
            username=username,
            email=email,
            hash_password="hash",
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def create_group(self, owner: User, name: str = "Grupo Teste") -> Group:
        group = Group(
            id=uuid.uuid4(),
            name=name,
            owner_id=owner.id,
        )
        self.session.add(group)
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def add_member(
        self, group: Group, user: User, role: str = "MEMBER"
    ) -> GroupMember:
        member = GroupMember(
            id=uuid.uuid4(),
            group_id=group.id,
            user_id=user.id,
            role=role,
        )
        self.session.add(member)
        await self.session.commit()
        await self.session.refresh(member)
        return member

    async def create_conversation(self, group: Group) -> Conversation:
        conversation = Conversation(group_id=group.id)
        self.session.add(conversation)
        await self.session.commit()
        await self.session.refresh(conversation)
        return conversation

    async def create_channel(
        self, group: Group, conversation: Conversation, name: str = "geral", is_default: bool = True
    ) -> Channel:
        channel = Channel(
            id=uuid.uuid4(),
            group_id=group.id,
            conversation_id=conversation.id,
            name=name,
            is_default=is_default,
        )
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)
        return channel


class TestChannelService:
    async def _setup(self, test_session: AsyncSession):
        setup = _ChannelSetup(test_session)
        owner = await setup.create_user("owner_channel", "owner_channel@test.com")
        member = await setup.create_user("member_channel", "member_channel@test.com")
        group = await setup.create_group(owner)
        await setup.add_member(group, owner, role="OWNER")
        await setup.add_member(group, member, role="MEMBER")
        return setup, owner, member, group

    async def test_list_channels(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        await setup.create_channel(group, conv, name="geral")

        service = ChannelService(test_session)
        channels = await service.list_channels(group.id, owner)
        assert len(channels) == 1
        assert channels[0].name == "geral"
        assert channels[0].is_default is True

    async def test_list_channels_member(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        await setup.create_channel(group, conv, name="geral")

        service = ChannelService(test_session)
        channels = await service.list_channels(group.id, member)
        assert len(channels) == 1

    async def test_list_channels_non_member_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        outsider = await setup.create_user("outsider_channel", "outsider_channel@test.com")

        service = ChannelService(test_session)
        with pytest.raises(HTTPException) as exc:
            await service.list_channels(group.id, outsider)
        assert exc.value.status_code == 403

    async def test_get_channel_by_id(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral")

        service = ChannelService(test_session)
        fetched = await service.get_channel(channel.id, owner)
        assert fetched.id == channel.id
        assert fetched.name == "geral"

    async def test_get_channel_non_member_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral")
        outsider = await setup.create_user("outsider2_channel", "outsider2_channel@test.com")

        service = ChannelService(test_session)
        with pytest.raises(HTTPException) as exc:
            await service.get_channel(channel.id, outsider)
        assert exc.value.status_code == 403

    async def test_create_channel_by_owner(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        data = ChannelCreate(
            group_id=group.id,
            conversation_id=0,
            name="dev",
            topic="Canal de desenvolvimento",
            is_default=False,
        )
        channel = await service.create_channel(group.id, owner, data)

        assert channel.id is not None
        assert channel.name == "dev"
        assert channel.topic == "Canal de desenvolvimento"
        assert channel.is_default is False
        assert channel.created_by == owner.id
        assert channel.conversation_id is not None

    async def test_create_channel_by_member_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        data = ChannelCreate(
            group_id=group.id,
            conversation_id=0,
            name="dev",
            is_default=False,
        )
        with pytest.raises(HTTPException) as exc:
            await service.create_channel(group.id, member, data)
        assert exc.value.status_code == 403

    async def test_create_channel_creates_conversation(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        data = ChannelCreate(
            group_id=group.id,
            conversation_id=0,
            name="dev",
            is_default=False,
        )
        channel = await service.create_channel(group.id, owner, data)

        # Verificar que a Conversation foi criada
        conv_repo = ConversationRepository(test_session)
        conversation = await conv_repo.get_conversation(channel.conversation_id)
        assert conversation is not None
        assert conversation.group_id == group.id

    async def test_create_channel_creates_participants(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        data = ChannelCreate(
            group_id=group.id,
            conversation_id=0,
            name="dev",
            is_default=False,
        )
        channel = await service.create_channel(group.id, owner, data)

        # Verificar que participants foram criados para owner e member
        statement = (
            select(ConversationParticipant)
            .where(ConversationParticipant.conversation_id == channel.conversation_id)
        )
        result = await test_session.exec(statement)
        participants = result.all()
        user_ids = {p.user_id for p in participants}
        assert owner.id in user_ids
        assert member.id in user_ids
        assert len(participants) == 2

    async def test_create_channel_duplicate_name_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        await setup.create_channel(group, conv, name="geral")

        service = ChannelService(test_session)
        conv2 = await setup.create_conversation(group)
        data = ChannelCreate(
            group_id=group.id,
            conversation_id=conv2.id,
            name="geral",
            is_default=False,
        )
        with pytest.raises(HTTPException) as exc:
            await service.create_channel(group.id, owner, data)
        assert exc.value.status_code == 400

    async def test_update_channel_by_owner(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral", is_default=False)

        service = ChannelService(test_session)
        data = ChannelUpdate(
            name="dev-atualizado",
            topic="Tópico atualizado",
        )
        updated = await service.update_channel(channel.id, owner, data)
        assert updated.name == "dev-atualizado"
        assert updated.topic == "Tópico atualizado"

    async def test_update_channel_by_member_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral", is_default=False)

        service = ChannelService(test_session)
        data = ChannelUpdate(
            name="dev-atualizado",
        )
        with pytest.raises(HTTPException) as exc:
            await service.update_channel(channel.id, member, data)
        assert exc.value.status_code == 403

    async def test_update_default_channel_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral", is_default=True)

        service = ChannelService(test_session)
        data = ChannelUpdate(
            name="geral-novo",
        )
        with pytest.raises(HTTPException) as exc:
            await service.update_channel(channel.id, owner, data)
        assert exc.value.status_code == 403

    async def test_delete_default_channel_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="geral", is_default=True)

        service = ChannelService(test_session)
        with pytest.raises(HTTPException) as exc:
            await service.delete_channel(channel.id, owner)
        assert exc.value.status_code == 403

    async def test_delete_channel_by_owner(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="dev", is_default=False)

        service = ChannelService(test_session)
        await service.delete_channel(channel.id, owner)

        # Canal não deve mais existir
        fetched = await service.channel_repo.get_by_id(channel.id)
        assert fetched is None

    async def test_delete_channel_by_member_blocked(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="dev", is_default=False)

        service = ChannelService(test_session)
        with pytest.raises(HTTPException) as exc:
            await service.delete_channel(channel.id, member)
        assert exc.value.status_code == 403

    async def test_delete_channel_preserves_conversation(self, test_session: AsyncSession):
        """Exclusão do canal não deve apagar a Conversation nem mensagens."""
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        channel = await setup.create_channel(group, conv, name="dev", is_default=False)

        service = ChannelService(test_session)
        await service.delete_channel(channel.id, owner)

        # Conversation deve continuar existindo
        conv_repo = ConversationRepository(test_session)
        conversation = await conv_repo.get_conversation(conv.id)
        assert conversation is not None

        # Canal não deve mais existir
        fetched = await service.channel_repo.get_by_id(channel.id)
        assert fetched is None

    async def test_isolation_between_groups(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        conv = await setup.create_conversation(group)
        await setup.create_channel(group, conv, name="geral")

        # Grupo diferente
        owner2 = await setup.create_user("owner2_channel", "owner2_channel@test.com")
        group2 = await setup.create_group(owner2, name="Grupo Dois")
        await setup.add_member(group2, owner2, role="OWNER")
        conv2 = await setup.create_conversation(group2)
        await setup.create_channel(group2, conv2, name="geral")

        service = ChannelService(test_session)
        channels_group1 = await service.list_channels(group.id, owner)
        channels_group2 = await service.list_channels(group2.id, owner2)

        assert len(channels_group1) == 1
        assert len(channels_group2) == 1
        assert channels_group1[0].group_id == group.id
        assert channels_group2[0].group_id == group2.id

    async def test_create_channel_atomicity_on_failure(self, test_session: AsyncSession):
        """Se houver falha, nada deve ser parcialmente criado."""
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        # Criar um canal com mesmo nome que já existe para forçar falha
        conv = await setup.create_conversation(group)
        await setup.create_channel(group, conv, name="geral")

        conv2 = await setup.create_conversation(group)
        data = ChannelCreate(
            group_id=group.id,
            conversation_id=conv2.id,
            name="geral",
            is_default=False,
        )
        try:
            await service.create_channel(group.id, owner, data)
        except HTTPException:
            pass

        # Nenhum canal adicional deve ter sido criado
        channels = await service.list_channels(group.id, owner)
        assert len(channels) == 1

    async def test_get_channel_nonexistent(self, test_session: AsyncSession):
        setup, owner, member, group = await self._setup(test_session)
        service = ChannelService(test_session)

        with pytest.raises(HTTPException) as exc:
            await service.get_channel(uuid.uuid4(), owner)
        assert exc.value.status_code == 404
