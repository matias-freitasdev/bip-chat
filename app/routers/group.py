import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.schemas.group import (
    GroupCreate,
    GroupUpdate,
    GroupRead,
    GroupMemberAdd,
    GroupRoleChange,
    GroupMemberRead,
)
from app.services.group import GroupService
from app.routers.websocket import manager
from sqlmodel.ext.asyncio.session import AsyncSession


router = APIRouter(prefix="/groups", tags=["groups"])


def get_group_service(session=Depends(get_session)) -> GroupService:
    return GroupService(session)


@router.post("/", response_model=GroupRead, status_code=status.HTTP_201_CREATED)
async def create_group(
    data: GroupCreate,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Criar um novo grupo."""
    return await service.create_group(current_user=current_user, data=data)


@router.get("/", response_model=list[GroupRead])
async def list_groups(
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Listar grupos dos quais o usuário é membro."""
    return await service.list_user_groups(current_user=current_user)


@router.get("/{group_id}", response_model=GroupRead)
async def get_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Obter detalhes de um grupo (apenas membros)."""
    return await service.get_group_details(group_id=group_id, current_user=current_user)


@router.patch("/{group_id}", response_model=GroupRead)
async def update_group(
    group_id: uuid.UUID,
    data: GroupUpdate,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Atualizar informações do grupo (apenas owner/admin)."""
    result = await service.update_group(group_id=group_id, current_user=current_user, data=data)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.updated",
                "data": {
                    "group_id": str(group_id),
                    "updated_by": current_user.id,
                },
            },
        )
    return result


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Excluir grupo (apenas owner)."""
    await service.delete_group(group_id=group_id, current_user=current_user)
    return None


@router.get("/{group_id}/members", response_model=list[GroupMemberRead])
async def list_members(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Listar membros do grupo (apenas membros)."""
    return await service.list_members(group_id=group_id, current_user=current_user)


@router.post("/{group_id}/members", response_model=GroupMemberRead, status_code=status.HTTP_201_CREATED)
async def add_member(
    group_id: uuid.UUID,
    data: GroupMemberAdd,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Adicionar membro ao grupo (apenas owner/admin)."""
    result = await service.add_member(group_id=group_id, current_user=current_user, data=data)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.member_joined",
                "data": {
                    "group_id": str(group_id),
                    "user_id": data.user_id,
                    "added_by": current_user.id,
                },
            },
        )
    return result


@router.delete("/{group_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    group_id: uuid.UUID,
    user_id: int,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Remover membro do grupo (apenas owner/admin)."""
    await service.remove_member(group_id=group_id, current_user=current_user, target_user_id=user_id)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.member_removed",
                "data": {
                    "group_id": str(group_id),
                    "user_id": user_id,
                    "removed_by": current_user.id,
                },
            },
        )
    return None


@router.post("/{group_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Sair do grupo."""
    await service.leave_group(group_id=group_id, current_user=current_user)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.member_left",
                "data": {
                    "group_id": str(group_id),
                    "user_id": current_user.id,
                },
            },
        )
    return None


@router.patch("/{group_id}/members/{user_id}/role", response_model=GroupMemberRead)
async def change_member_role(
    group_id: uuid.UUID,
    user_id: int,
    data: GroupRoleChange,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Alterar o papel de um membro (apenas owner)."""
    result = await service.change_member_role(
        group_id=group_id, current_user=current_user, target_user_id=user_id, data=data
    )
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.updated",
                "data": {
                    "group_id": str(group_id),
                    "updated_by": current_user.id,
                    "target_user_id": user_id,
                    "new_role": data.role,
                },
            },
        )
    return result
