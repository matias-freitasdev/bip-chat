from fastapi import HTTPException, status
from sqlmodel import select
import uuid

from app.models.channel import ChannelCategory, Channel
from app.models.group import Group, GroupMember
from app.repository.channel_category import ChannelCategoryRepository
from app.repository.channel import ChannelRepository
from app.repository.group import GroupMemberRepository
from app.models.user import User
from app.schemas.channel import (
    ChannelCategoryCreate,
    ChannelCategoryRead,
    ChannelCategoryUpdate,
)


class ChannelCategoryService:

    def __init__(
        self,
        session,
        category_repo: ChannelCategoryRepository | None = None,
        channel_repo: ChannelRepository | None = None,
        member_repo: GroupMemberRepository | None = None,
    ) -> None:
        self.session = session
        self.category_repo = category_repo or ChannelCategoryRepository(session)
        self.channel_repo = channel_repo or ChannelRepository(session)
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

    # ------------------------------------------------------------------
    # Categorias
    # ------------------------------------------------------------------

    async def list_categories(self, group_id, current_user: User) -> list[ChannelCategoryRead]:
        """Listar categorias de um grupo com contagem de canais (apenas membros)."""
        group = await self._get_group_or_404(group_id)
        await self._require_membership(group_id, current_user.id)

        rows = await self.category_repo.list_by_group_with_counts(group_id)
        return [
            ChannelCategoryRead(
                id=row["category"].id,
                group_id=row["category"].group_id,
                name=row["category"].name,
                color=row["category"].color,
                order=row["category"].order,
                created_at=row["category"].created_at,
                channel_count=row["channel_count"],
            )
            for row in rows
        ]

    async def get_category(self, category_id, current_user: User) -> ChannelCategoryRead:
        """Obter detalhes de uma categoria (apenas membros do grupo)."""
        category = await self._require_category_access(category_id, current_user.id)

        # Contar canais na categoria
        channels = await self.channel_repo.list_by_category(category.group_id, category.id)

        return ChannelCategoryRead(
            id=category.id,
            group_id=category.group_id,
            name=category.name,
            color=category.color,
            order=category.order,
            created_at=category.created_at,
            channel_count=len(channels),
        )

    async def create_category(
        self, group_id, current_user: User, data: ChannelCategoryCreate
    ) -> ChannelCategoryRead:
        """Criar uma nova categoria no grupo (apenas OWNER)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner(group_id, current_user.id)

        # Verificar nome duplicado dentro do grupo
        existing = await self.category_repo.list_by_group(group_id)
        if any(c.name == data.name for c in existing):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Já existe uma categoria com este nome neste grupo",
            )

        next_order = await self.category_repo.get_next_order(group_id)

        category = ChannelCategory(
            group_id=group_id,
            name=data.name,
            color=data.color,
            order=next_order,
        )

        self.session.add(category)
        await self.session.commit()
        await self.session.refresh(category)

        return ChannelCategoryRead(
            id=category.id,
            group_id=category.group_id,
            name=category.name,
            color=category.color,
            order=category.order,
            created_at=category.created_at,
            channel_count=0,
        )

    async def update_category(
        self, category_id, current_user: User, data: ChannelCategoryUpdate
    ) -> ChannelCategoryRead:
        """Renomear uma categoria (apenas OWNER)."""
        category = await self._require_category_access(category_id, current_user.id)
        group = await self._get_group_or_404(category.group_id)
        await self._require_owner(category.group_id, current_user.id)

        # Verificar nome duplicado dentro do grupo (excluindo a própria categoria)
        if data.name is not None:
            existing = await self.category_repo.list_by_group(category.group_id)
            if any(c.id != category.id and c.name == data.name for c in existing):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Já existe uma categoria com este nome neste grupo",
                )
            category.name = data.name

        if data.color is not None:
            category.color = data.color

        self.session.add(category)
        await self.session.commit()
        await self.session.refresh(category)

        # Contar canais na categoria
        channels = await self.channel_repo.list_by_category(category.group_id, category.id)

        return ChannelCategoryRead(
            id=category.id,
            group_id=category.group_id,
            name=category.name,
            color=category.color,
            order=category.order,
            created_at=category.created_at,
            channel_count=len(channels),
        )

    async def delete_category(self, category_id, current_user: User) -> None:
        """Excluir uma categoria (apenas OWNER).

        Os canais da categoria não são excluídos — ficam sem categoria.
        """
        category = await self._require_category_access(category_id, current_user.id)
        group = await self._get_group_or_404(category.group_id)
        await self._require_owner(category.group_id, current_user.id)

        # Remover a associação de categoria dos canais (definir category_id como NULL)
        channels = await self.channel_repo.list_by_category(category.group_id, category.id)
        for ch in channels:
            ch.category_id = None
            self.session.add(ch)

        await self.category_repo.delete(category)
