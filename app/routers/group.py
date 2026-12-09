import uuid
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Request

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
    GroupInviteCodeRead,
    GroupInviteCodeGenerate,
    GroupJoinByCodeRequest,
    GroupJoinByCodeResponse,
    GroupRoleCreate,
    GroupRoleUpdate,
    GroupRoleRead,
    GroupRoleAssign,
)
from app.services.group import GroupService
from app.routers.websocket import manager
from app.utils.upload import save_group_image, remove_file
from app.utils.rate_limit import check_invite_code_rate_limit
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


# ------------------------------------------------------------------
# Imagem de perfil do grupo
# ------------------------------------------------------------------


@router.post("/{group_id}/image", response_model=GroupRead)
async def upload_group_image(
    group_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Fazer upload da imagem de perfil do grupo (apenas owner/admin)."""
    group = await service._get_group_or_404(group_id)
    await service._require_owner_or_admin(group_id, current_user.id)

    old_image_url = group.image_url

    # Salvar a nova imagem primeiro
    image_url = await save_group_image(file, group.id)

    try:
        group = await service.group_repo.update(group, image_url=image_url)
    except Exception:
        await remove_file(image_url)
        raise

    # Remover a imagem antiga depois de salvar a nova no banco
    if old_image_url:
        await remove_file(old_image_url)

    members = await service.member_repo.list_members(group_id)
    return service._group_to_read(group, members)


@router.delete("/{group_id}/image", status_code=status.HTTP_204_NO_CONTENT)
async def remove_group_image(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Remover a imagem de perfil do grupo (apenas owner/admin)."""
    group = await service._get_group_or_404(group_id)
    await service._require_owner_or_admin(group_id, current_user.id)

    if group.image_url:
        await remove_file(group.image_url)

    await service.group_repo.update(group, image_url=None)
    return None


# ------------------------------------------------------------------
# Código de convite do grupo
# ------------------------------------------------------------------


@router.get("/{group_id}/invite-code", response_model=GroupInviteCodeRead)
async def get_invite_code(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Obter o código de convite atual do grupo (apenas owner/admin)."""
    return await service.get_invite_code(group_id=group_id, current_user=current_user)


@router.post("/{group_id}/invite-code/regenerate", response_model=GroupInviteCodeRead)
async def regenerate_invite_code(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Gerar um novo código de convite para o grupo (apenas owner/admin)."""
    return await service.regenerate_invite_code(group_id=group_id, current_user=current_user)


@router.delete("/{group_id}/invite-code", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invite_code(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Revogar o código de convite do grupo (apenas owner/admin)."""
    await service.revoke_invite_code(group_id=group_id, current_user=current_user)
    return None


@router.post("/join-by-code", response_model=GroupJoinByCodeResponse)
async def join_group_by_code(
    request: Request,
    data: GroupJoinByCodeRequest,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Entrar em um grupo usando o código de convite (após confirmação explícita)."""
    client_ip = request.client.host if request.client else "unknown"
    check_invite_code_rate_limit(f"join:{client_ip}")
    return await service.join_group_by_code(code=data.code, current_user=current_user)


@router.post("/validate-invite-code", response_model=GroupJoinByCodeResponse)
async def validate_invite_code(
    request: Request,
    data: GroupJoinByCodeRequest,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Validar código de convite e retornar dados do grupo.

    Não adiciona o usuário ao grupo. Apenas verifica se o código é válido.
    Usado antes da confirmação explícita de entrada.
    """
    client_ip = request.client.host if request.client else "unknown"
    check_invite_code_rate_limit(f"validate:{client_ip}")
    return await service.validate_invite_code(code=data.code, current_user=current_user)


# ------------------------------------------------------------------
# Cargos personalizados de grupo
# ------------------------------------------------------------------


@router.get("/{group_id}/roles", response_model=list[GroupRoleRead])
async def list_roles(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Listar cargos de um grupo (apenas membros)."""
    return await service.list_roles(group_id=group_id, current_user=current_user)


@router.post("/{group_id}/roles", response_model=GroupRoleRead, status_code=status.HTTP_201_CREATED)
async def create_role(
    group_id: uuid.UUID,
    data: GroupRoleCreate,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Criar cargo (apenas owner/admin)."""
    result = await service.create_role(group_id=group_id, current_user=current_user, data=data)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.role_created",
                "data": {
                    "group_id": str(group_id),
                    "role": result.model_dump(mode="json"),
                    "created_by": current_user.id,
                },
            },
        )
    return result


@router.patch("/{group_id}/roles/{role_id}", response_model=GroupRoleRead)
async def update_role(
    group_id: uuid.UUID,
    role_id: uuid.UUID,
    data: GroupRoleUpdate,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Editar cargo (apenas owner/admin)."""
    result = await service.update_role(
        group_id=group_id, current_user=current_user, role_id=role_id, data=data
    )
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.role_updated",
                "data": {
                    "group_id": str(group_id),
                    "role": result.model_dump(mode="json"),
                    "updated_by": current_user.id,
                },
            },
        )
    return result


@router.delete("/{group_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    group_id: uuid.UUID,
    role_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Excluir cargo (apenas owner/admin)."""
    await service.delete_role(group_id=group_id, current_user=current_user, role_id=role_id)
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.role_deleted",
                "data": {
                    "group_id": str(group_id),
                    "role_id": str(role_id),
                    "deleted_by": current_user.id,
                },
            },
        )
    return None


@router.post(
    "/{group_id}/members/{user_id}/roles",
    response_model=GroupMemberRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_role_to_member(
    group_id: uuid.UUID,
    user_id: int,
    data: GroupRoleAssign,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Adicionar um cargo a um membro (apenas owner/admin)."""
    result = await service.add_role_to_member(
        group_id=group_id, current_user=current_user, target_user_id=user_id, data=data
    )
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.member_role_added",
                "data": {
                    "group_id": str(group_id),
                    "user_id": user_id,
                    "role_id": str(data.role_id),
                    "roles": [r.model_dump(mode="json") for r in result.roles],
                    "assigned_by": current_user.id,
                },
            },
        )
    return result


@router.delete(
    "/{group_id}/members/{user_id}/roles/{role_id}",
    response_model=GroupMemberRead,
)
async def remove_role_from_member(
    group_id: uuid.UUID,
    user_id: int,
    role_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Remover um cargo específico de um membro (apenas owner/admin)."""
    result = await service.remove_role_from_member(
        group_id=group_id, current_user=current_user, target_user_id=user_id, role_id=role_id
    )
    conv_id = await service.get_group_conversation_id(group_id)
    if conv_id:
        await manager.broadcast_to_conversation(
            conv_id,
            {
                "type": "group.member_role_removed",
                "data": {
                    "group_id": str(group_id),
                    "user_id": user_id,
                    "role_id": str(role_id),
                    "roles": [r.model_dump(mode="json") for r in result.roles],
                    "removed_by": current_user.id,
                },
            },
        )
    return result


@router.get("/{group_id}/members/{user_id}/roles", response_model=list[GroupRoleRead])
async def get_member_roles(
    group_id: uuid.UUID,
    user_id: int,
    current_user: User = Depends(get_current_user),
    service: GroupService = Depends(get_group_service),
):
    """Consultar os cargos personalizados de um membro dentro de um grupo.

    Retorna lista (vazia se não tiver cargos).
    Usado para exibição contextual no perfil.
    """
    await service._require_membership(group_id, current_user.id)
    return await service.get_member_roles_in_group(group_id=group_id, user_id=user_id)
