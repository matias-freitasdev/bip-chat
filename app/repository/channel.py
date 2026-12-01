import uuid
from sqlmodel import select, func
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.channel import Channel


class ChannelRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, channel: Channel) -> Channel:
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)
        return channel

    async def get_by_id(self, channel_id: uuid.UUID) -> Channel | None:
        statement = select(Channel).where(Channel.id == channel_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_conversation_id(self, conversation_id: int) -> Channel | None:
        statement = select(Channel).where(Channel.conversation_id == conversation_id)
        result = await self.session.exec(statement)
        return result.first()

    async def list_by_group(self, group_id: uuid.UUID) -> list[Channel]:
        statement = (
            select(Channel)
            .where(Channel.group_id == group_id)
            .order_by(Channel.category_id.is_(None), Channel.category_id, Channel.order, Channel.name)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def list_by_category(self, group_id: uuid.UUID, category_id: uuid.UUID | None) -> list[Channel]:
        statement = (
            select(Channel)
            .where(Channel.group_id == group_id, Channel.category_id == category_id)
            .order_by(Channel.order, Channel.name)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def get_default_by_group(self, group_id: uuid.UUID) -> Channel | None:
        statement = select(Channel).where(
            Channel.group_id == group_id,
            Channel.is_default == True,
        )
        result = await self.session.exec(statement)
        return result.first()

    async def update(self, channel: Channel, **kwargs) -> Channel:
        for key, value in kwargs.items():
            setattr(channel, key, value)
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)
        return channel

    async def delete(self, channel: Channel) -> None:
        await self.session.delete(channel)
        await self.session.commit()
