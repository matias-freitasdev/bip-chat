import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.schemas.channel import (
    ChannelCreate,
    ChannelCreateRequest,
    ChannelRead,
    ChannelUpdate,
)
from app.services.channel import ChannelService
from app.socketio_server import sio


router = APIRouter(tags=["channels"])


def get_channel_service(session=Depends(get_session)) -> ChannelService:
    return ChannelService(session)


@router.get(
    "/groups/{group_id}/channels",
    response_model=list[ChannelRead],
    status_code=status.HTTP_200_OK,
)
async def list_channels(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> list[ChannelRead]:
    """Listar canais de um grupo (apenas membros)."""
    return await service.list_channels(group_id=group_id, current_user=current_user)


@router.post(
    "/groups/{group_id}/channels",
    response_model=ChannelRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_channel(
    group_id: uuid.UUID,
    data: ChannelCreateRequest,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> ChannelRead:
    """Criar um novo canal no grupo (apenas OWNER)."""
    channel_create = ChannelCreate(
        group_id=group_id,
        conversation_id=0,
        name=data.name,
        topic=data.topic,
        is_default=data.is_default,
        category_id=data.category_id,
    )
    result = await service.create_channel(
        group_id=group_id, current_user=current_user, data=channel_create
    )
    try:
        members = await service.member_repo.list_members(group_id)
        for m in members:
            await sio.emit("group:channel_created", {"group_id": str(group_id), "channel_id": str(result.id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return result


@router.get(
    "/channels/{channel_id}",
    response_model=ChannelRead,
    status_code=status.HTTP_200_OK,
)
async def get_channel(
    channel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> ChannelRead:
    """Obter detalhes de um canal (apenas membros do grupo)."""
    return await service.get_channel(channel_id=channel_id, current_user=current_user)


@router.patch(
    "/channels/{channel_id}",
    response_model=ChannelRead,
    status_code=status.HTTP_200_OK,
)
async def update_channel(
    channel_id: uuid.UUID,
    data: ChannelUpdate,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> ChannelRead:
    """Atualizar nome, tópico e categoria de um canal (apenas OWNER)."""
    result = await service.update_channel(
        channel_id=channel_id, current_user=current_user, data=data
    )
    try:
        members = await service.member_repo.list_members(result.group_id)
        for m in members:
            await sio.emit("group:channel_updated", {"group_id": str(result.group_id), "channel_id": str(result.id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return result


@router.patch(
    "/channels/{channel_id}/category",
    response_model=ChannelRead,
    status_code=status.HTTP_200_OK,
)
async def move_channel(
    channel_id: uuid.UUID,
    category_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> ChannelRead:
    """Mover um canal para outra categoria (ou remover da categoria). Apenas OWNER."""
    result = await service.move_channel(
        channel_id=channel_id, category_id=category_id, current_user=current_user
    )
    try:
        members = await service.member_repo.list_members(result.group_id)
        for m in members:
            await sio.emit("group:channel_updated", {"group_id": str(result.group_id), "channel_id": str(result.id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return result


@router.delete(
    "/channels/{channel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_channel(
    channel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: ChannelService = Depends(get_channel_service),
) -> None:
    """Excluir um canal (apenas OWNER). Preserva a Conversation e mensagens."""
    ch = await service.channel_repo.get_by_id(channel_id)
    group_id = ch.group_id if ch else None
    members = await service.member_repo.list_members(group_id) if group_id else []
    await service.delete_channel(channel_id=channel_id, current_user=current_user)
    try:
        for m in members:
            await sio.emit("group:channel_deleted", {"group_id": str(group_id), "channel_id": str(channel_id)}, to=f"user:{m.user_id}")
    except Exception:
        pass
    return None
