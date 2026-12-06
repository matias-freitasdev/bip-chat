import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.schemas.channel import (
    ChannelCategoryCreate,
    ChannelCategoryRead,
    ChannelCategoryUpdate,
)
from app.services.channel_category import ChannelCategoryService
from app.socketio_server import sio


router = APIRouter(tags=["channel-categories"])


def get_category_service(session=Depends(get_session)) -> ChannelCategoryService:
    return ChannelCategoryService(session)


@router.get(
    "/groups/{group_id}/categories",
    response_model=list[ChannelCategoryRead],
    status_code=status.HTTP_200_OK,
)
async def list_categories(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelCategoryService = Depends(get_category_service),
) -> list[ChannelCategoryRead]:
    """Listar categorias de um grupo com contagem de canais (apenas membros)."""
    return await service.list_categories(group_id=group_id, current_user=current_user)


@router.get(
    "/categories/{category_id}",
    response_model=ChannelCategoryRead,
    status_code=status.HTTP_200_OK,
)
async def get_category(
    category_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelCategoryService = Depends(get_category_service),
) -> ChannelCategoryRead:
    """Obter detalhes de uma categoria (apenas membros do grupo)."""
    return await service.get_category(category_id=category_id, current_user=current_user)


@router.post(
    "/groups/{group_id}/categories",
    response_model=ChannelCategoryRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    group_id: uuid.UUID,
    data: ChannelCategoryCreate,
    current_user: User = Depends(get_current_user),
    service: ChannelCategoryService = Depends(get_category_service),
) -> ChannelCategoryRead:
    """Criar uma nova categoria no grupo (apenas OWNER)."""
    result = await service.create_category(
        group_id=group_id, current_user=current_user, data=data
    )
    try:
        members = await service.member_repo.list_members(group_id)
        for m in members:
            await sio.emit("group:category_created", {"group_id": str(group_id), "category_id": str(result.id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return result


@router.patch(
    "/categories/{category_id}",
    response_model=ChannelCategoryRead,
    status_code=status.HTTP_200_OK,
)
async def update_category(
    category_id: uuid.UUID,
    data: ChannelCategoryUpdate,
    current_user: User = Depends(get_current_user),
    service: ChannelCategoryService = Depends(get_category_service),
) -> ChannelCategoryRead:
    """Renomear uma categoria (apenas OWNER)."""
    result = await service.update_category(
        category_id=category_id, current_user=current_user, data=data
    )
    try:
        members = await service.member_repo.list_members(result.group_id)
        for m in members:
            await sio.emit("group:category_updated", {"group_id": str(result.group_id), "category_id": str(result.id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return result


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_category(
    category_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelCategoryService = Depends(get_category_service),
) -> None:
    """Excluir uma categoria (apenas OWNER). Canais ficam sem categoria."""
    cat = await service._get_category_or_404(category_id)
    group_id = cat.group_id
    members = await service.member_repo.list_members(group_id)
    await service.delete_category(category_id=category_id, current_user=current_user)
    try:
        for m in members:
            await sio.emit("group:category_deleted", {"group_id": str(group_id), "category_id": str(category_id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return None
