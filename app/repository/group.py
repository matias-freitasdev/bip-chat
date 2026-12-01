from datetime import UTC, datetime
import uuid
from sqlmodel import select, and_

from app.models.group import Group, GroupMember


class GroupRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def create(self, name: str, owner_id: int, description: str | None = None, image_url: str | None = None) -> Group:
        group = Group(
            name=name,
            description=description,
            image_url=image_url,
            owner_id=owner_id,
        )
        self.session.add(group)
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def get_by_id(self, group_id: uuid) -> Group | None:
        statement = select(Group).where(Group.id == group_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_invite_code(self, invite_code: str) -> Group | None:
        """Buscar grupo pelo código de convite."""
        statement = select(Group).where(Group.invite_code == invite_code)
        result = await self.session.exec(statement)
        return result.first()

    async def list_by_user(self, user_id: int) -> list[Group]:
        """Lista grupos dos quais o usuário é membro."""
        statement = (
            select(Group)
            .join(GroupMember, GroupMember.group_id == Group.id)
            .where(GroupMember.user_id == user_id)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def update(self, group: Group, name: str | None = None, description: str | None = None, image_url: str | None = None) -> Group:
        if name is not None:
            group.name = name
        if description is not None:
            group.description = description
        if image_url is not None:
            group.image_url = image_url
        group.updated_at = datetime.now(UTC)
        self.session.add(group)
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def delete(self, group: Group) -> None:
        await self.session.delete(group)
        await self.session.commit()


class GroupMemberRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def get_by_group_and_user(self, group_id: uuid, user_id: int) -> GroupMember | None:
        statement = select(GroupMember).where(
            and_(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
            )
        )
        result = await self.session.exec(statement)
        return result.first()

    async def list_members(self, group_id: uuid) -> list[GroupMember]:
        statement = select(GroupMember).where(GroupMember.group_id == group_id)
        result = await self.session.exec(statement)
        return result.all()

    async def add_member(self, group_id: uuid, user_id: int, role: str = "MEMBER") -> GroupMember:
        member = GroupMember(
            group_id=group_id,
            user_id=user_id,
            role=role,
        )
        self.session.add(member)
        await self.session.commit()
        await self.session.refresh(member)
        return member

    async def remove_member(self, member: GroupMember) -> None:
        await self.session.delete(member)
        await self.session.commit()

    async def update_role(self, member: GroupMember, role: str) -> GroupMember:
        member.role = role
        self.session.add(member)
        await self.session.commit()
        await self.session.refresh(member)
        return member

    async def is_member(self, group_id: uuid, user_id: int) -> bool:
        member = await self.get_by_group_and_user(group_id, user_id)
        return member is not None

    async def get_user_role(self, group_id: uuid, user_id: int) -> str | None:
        member = await self.get_by_group_and_user(group_id, user_id)
        return member.role if member else None

    async def count_owners(self, group_id: uuid) -> int:
        statement = select(GroupMember).where(
            and_(
                GroupMember.group_id == group_id,
                GroupMember.role == "OWNER",
            )
        )
        result = await self.session.exec(statement)
        return len(result.all())
