import pytest
import uuid
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.channel import Channel
from app.models.group import Group
from app.models.conversation import Conversation
from app.repository.channel import ChannelRepository
from tests.conftest import test_session

pytestmark = pytest.mark.asyncio


class TestChannelModel:
    async def test_create_channel_model(self, test_session: AsyncSession):
        group = Group(id=uuid.uuid4(), name="Grupo Teste", owner_id=None)
        test_session.add(group)
        await test_session.commit()

        conversation = Conversation(group_id=group.id)
        test_session.add(conversation)
        await test_session.commit()
        await test_session.refresh(conversation)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
            topic="Canal padrão do grupo",
            is_default=True,
        )
        test_session.add(channel)
        await test_session.commit()
        await test_session.refresh(channel)

        assert channel.id is not None
        assert isinstance(channel.id, uuid.UUID)
        assert channel.group_id == group.id
        assert channel.conversation_id == conversation.id
        assert channel.name == "geral"
        assert channel.topic == "Canal padrão do grupo"
        assert channel.created_by is None
        assert channel.created_at is not None
        assert channel.is_default is True


class TestChannelRepository:
    async def _setup_group_and_conversation(self, test_session: AsyncSession):
        group = Group(id=uuid.uuid4(), name="Grupo Teste", owner_id=None)
        test_session.add(group)
        await test_session.commit()

        conversation = Conversation(group_id=group.id)
        test_session.add(conversation)
        await test_session.commit()
        await test_session.refresh(conversation)

        return group, conversation

    async def test_create_and_get_by_id(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
            is_default=True,
        )
        created = await repo.create(channel)

        assert created.id is not None
        fetched = await repo.get_by_id(created.id)
        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.name == "geral"
        assert fetched.is_default is True

    async def test_get_by_conversation_id(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
        )
        await repo.create(channel)

        fetched = await repo.get_by_conversation_id(conversation.id)
        assert fetched is not None
        assert fetched.conversation_id == conversation.id

    async def test_list_by_group(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        ch1 = Channel(group_id=group.id, conversation_id=conversation.id, name="geral")
        await repo.create(ch1)

        conversation2 = Conversation(group_id=group.id)
        test_session.add(conversation2)
        await test_session.commit()
        await test_session.refresh(conversation2)

        ch2 = Channel(group_id=group.id, conversation_id=conversation2.id, name="dev")
        await repo.create(ch2)

        channels = await repo.list_by_group(group.id)
        assert len(channels) == 2
        names = {c.name for c in channels}
        assert names == {"geral", "dev"}

    async def test_get_default_by_group(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
            is_default=True,
        )
        await repo.create(channel)

        default = await repo.get_default_by_group(group.id)
        assert default is not None
        assert default.is_default is True
        assert default.name == "geral"

    async def test_update_channel(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
        )
        created = await repo.create(channel)

        updated = await repo.update(created, name="geral-atualizado", topic="Novo tópico")
        assert updated.name == "geral-atualizado"
        assert updated.topic == "Novo tópico"

    async def test_delete_channel(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        channel = Channel(
            group_id=group.id,
            conversation_id=conversation.id,
            name="geral",
        )
        created = await repo.create(channel)

        await repo.delete(created)
        fetched = await repo.get_by_id(created.id)
        assert fetched is None

    async def test_unique_conversation_id(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        ch1 = Channel(group_id=group.id, conversation_id=conversation.id, name="geral")
        await repo.create(ch1)

        ch2 = Channel(group_id=group.id, conversation_id=conversation.id, name="outro")
        test_session.add(ch2)
        with pytest.raises(IntegrityError):
            await test_session.commit()

    async def test_unique_name_per_group(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)
        group, conversation = await self._setup_group_and_conversation(test_session)

        ch1 = Channel(group_id=group.id, conversation_id=conversation.id, name="geral")
        await repo.create(ch1)

        conversation2 = Conversation(group_id=group.id)
        test_session.add(conversation2)
        await test_session.commit()
        await test_session.refresh(conversation2)

        ch2 = Channel(group_id=group.id, conversation_id=conversation2.id, name="geral")
        test_session.add(ch2)
        with pytest.raises(IntegrityError):
            await test_session.commit()

    async def test_same_name_different_groups_allowed(self, test_session: AsyncSession):
        repo = ChannelRepository(test_session)

        group1 = Group(id=uuid.uuid4(), name="Grupo Um", owner_id=None)
        test_session.add(group1)
        await test_session.commit()

        conv1 = Conversation(group_id=group1.id)
        test_session.add(conv1)
        await test_session.commit()
        await test_session.refresh(conv1)

        group2 = Group(id=uuid.uuid4(), name="Grupo Dois", owner_id=None)
        test_session.add(group2)
        await test_session.commit()

        conv2 = Conversation(group_id=group2.id)
        test_session.add(conv2)
        await test_session.commit()
        await test_session.refresh(conv2)

        ch1 = Channel(group_id=group1.id, conversation_id=conv1.id, name="geral")
        await repo.create(ch1)

        ch2 = Channel(group_id=group2.id, conversation_id=conv2.id, name="geral")
        created = await repo.create(ch2)
        assert created.id is not None
        assert created.group_id == group2.id
        assert created.name == "geral"
