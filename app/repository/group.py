from datetime import UTC, datetime
import uuid
from sqlmodel import select, and_

from app.models.group import Group, GroupMember, GroupRole, GroupMemberRole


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
        # Remover associações de cargos antes de excluir o membro
        statement = select(GroupMemberRole).where(GroupMemberRole.member_id == member.id)
        result = await self.session.exec(statement)
        for link in result.all():
            await self.session.delete(link)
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


class GroupRoleRepository:
    """Repository para cargos personalizados de grupo."""

    def __init__(self, session) -> None:
        self.session = session

    async def create(self, group_id: uuid, name: str, color: str, order: int) -> GroupRole:
        role = GroupRole(group_id=group_id, name=name, color=color, order=order)
        self.session.add(role)
        await self.session.commit()
        await self.session.refresh(role)
        return role

    async def get_by_id(self, role_id: uuid) -> GroupRole | None:
        statement = select(GroupRole).where(GroupRole.id == role_id)
        result = await self.session.exec(statement)
        return result.first()

    async def list_by_group(self, group_id: uuid) -> list[GroupRole]:
        statement = (
            select(GroupRole)
            .where(GroupRole.group_id == group_id)
            .order_by(GroupRole.order, GroupRole.created_at)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def update(
        self,
        role: GroupRole,
        name: str | None = None,
        color: str | None = None,
        order: int | None = None,
    ) -> GroupRole:
        if name is not None:
            role.name = name
        if color is not None:
            role.color = color
        if order is not None:
            role.order = order
        self.session.add(role)
        await self.session.commit()
        await self.session.refresh(role)
        return role

    async def delete(self, role: GroupRole) -> None:
        # Remover associações antes de excluir o cargo
        await self.remove_roles_by_role_id(role.id)
        await self.session.delete(role)
        await self.session.commit()

    async def add_role_to_member(self, member_id: uuid, role_id: uuid) -> GroupMemberRole:
        """Adiciona um cargo a um membro (many-to-many)."""
        link = GroupMemberRole(member_id=member_id, role_id=role_id)
        self.session.add(link)
        await self.session.commit()
        await self.session.refresh(link)
        return link

    async def remove_role_from_member(self, member_id: uuid, role_id: uuid) -> bool:
        """Remove um cargo específico de um membro. Retorna True se removeu."""
        statement = select(GroupMemberRole).where(
            and_(
                GroupMemberRole.member_id == member_id,
                GroupMemberRole.role_id == role_id,
            )
        )
        result = await self.session.exec(statement)
        link = result.first()
        if not link:
            return False
        await self.session.delete(link)
        await self.session.commit()
        return True

    async def remove_all_roles_from_member(self, member_id: uuid) -> None:
        """Remove todos os cargos de um membro."""
        statement = select(GroupMemberRole).where(GroupMemberRole.member_id == member_id)
        result = await self.session.exec(statement)
        for link in result.all():
            await self.session.delete(link)
        await self.session.commit()

    async def list_member_roles(self, member_id: uuid) -> list[GroupRole]:
        """Lista os cargos de um membro, ordenados por order e created_at."""
        statement = (
            select(GroupRole)
            .join(GroupMemberRole, GroupMemberRole.role_id == GroupRole.id)
            .where(GroupMemberRole.member_id == member_id)
            .order_by(GroupRole.order, GroupRole.created_at)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def get_member_roles_in_group(self, group_id: uuid, user_id: int) -> list[GroupRole]:
        """Retorna os cargos personalizados de um membro dentro de um grupo."""
        statement = (
            select(GroupRole)
            .join(GroupMemberRole, GroupMemberRole.role_id == GroupRole.id)
            .join(GroupMember, GroupMember.id == GroupMemberRole.member_id)
            .where(
                and_(
                    GroupMember.group_id == group_id,
                    GroupMember.user_id == user_id,
                )
            )
            .order_by(GroupRole.order, GroupRole.created_at)
        )
        result = await self.session.exec(statement)
        return result.all()

    async def member_has_role(self, member_id: uuid, role_id: uuid) -> bool:
        """Verifica se um membro já tem um cargo específico."""
        statement = select(GroupMemberRole).where(
            and_(
                GroupMemberRole.member_id == member_id,
                GroupMemberRole.role_id == role_id,
            )
        )
        result = await self.session.exec(statement)
        return result.first() is not None

    async def remove_roles_by_role_id(self, role_id: uuid) -> None:
        """Remove todas as associações de um cargo (ao excluir o cargo)."""
        statement = select(GroupMemberRole).where(GroupMemberRole.role_id == role_id)
        result = await self.session.exec(statement)
        for link in result.all():
            await self.session.delete(link)
        await self.session.commit()
