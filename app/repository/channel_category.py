import uuid
from sqlmodel import select, func
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.channel import Channel, ChannelCategory


class ChannelCategoryRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, category: ChannelCategory) -> ChannelCategory:
        self.session.add(category)
        await self.session.commit()
        await self.session.refresh(category)
        return category

    async def get_by_id(self, category_id: uuid.UUID) -> ChannelCategory | None:
        statement = select(ChannelCategory).where(ChannelCategory.id == category_id)
        result = await self.session.exec(statement)
        return result.first()

    async def list_by_group(self, group_id: uuid.UUID) -> list[ChannelCategory]:
        statement = (
            select(ChannelCategory)
            .where(ChannelCategory.group_id == group_id)
            .order_by(ChannelCategory.order, ChannelCategory.name)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def list_by_group_with_counts(self, group_id: uuid.UUID) -> list[ChannelCategory]:
        """Lista categorias com contagem de canais em cada uma."""
        # Contar canais por categoria
        channel_counts = (
            select(Channel.category_id, func.count(Channel.id).label("count"))
            .where(Channel.group_id == group_id)
            .group_by(Channel.category_id)
            .subquery()
        )

        statement = (
            select(ChannelCategory, channel_counts.c.count)
            .outerjoin(
                channel_counts,
                ChannelCategory.id == channel_counts.c.category_id,
            )
            .where(ChannelCategory.group_id == group_id)
            .order_by(ChannelCategory.order, ChannelCategory.name)
        )
        result = await self.session.exec(statement)
        rows = result.all()
        return [
            {"category": cat, "channel_count": count or 0}
            for cat, count in rows
        ]

    async def update(self, category: ChannelCategory, **kwargs) -> ChannelCategory:
        for key, value in kwargs.items():
            setattr(category, key, value)
        self.session.add(category)
        await self.session.commit()
        await self.session.refresh(category)
        return category

    async def delete(self, category: ChannelCategory) -> None:
        await self.session.delete(category)
        await self.session.commit()

    async def get_next_order(self, group_id: uuid.UUID) -> int:
        statement = (
            select(func.max(ChannelCategory.order))
            .where(ChannelCategory.group_id == group_id)
        )
        result = await self.session.exec(statement)
        max_order = result.first()
        return (max_order or 0) + 1
