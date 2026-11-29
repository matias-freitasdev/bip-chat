from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User as UserDB
from app.repository.friendship import FriendshipRepository
from app.repository.profile import ProfileRepository
from app.repository.user import UserRepository
from app.schemas.profile import (
    ProfileRead,
    ProfileUpdate,
    PasswordChange,
    AvatarUploadResponse,
    BannerUploadResponse,
)
from app.services.profile import ProfileService


router = APIRouter(prefix="/profile", tags=["profile"])


def get_profile_service(session: AsyncSession = Depends(get_session)) -> ProfileService:
    return ProfileService(
        profile_repo=ProfileRepository(session),
        user_repo=UserRepository(session),
        friendship_repo=FriendshipRepository(session),
    )


@router.get("/me", response_model=ProfileRead)
async def get_my_profile(
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Obter o próprio perfil do usuário autenticado."""
    return await service.get_my_profile(current_user.id)


@router.get("/{user_id}", response_model=ProfileRead)
async def get_user_profile(
    user_id: int,
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Obter perfil de outro usuário (público)."""
    return await service.get_user_profile(user_id, current_user.id)


@router.patch("/me", response_model=ProfileRead)
async def update_my_profile(
    data: ProfileUpdate,
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Atualizar informações do próprio perfil."""
    return await service.update_my_profile(current_user.id, data)


@router.post("/me/avatar", response_model=AvatarUploadResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Fazer upload de avatar do usuário autenticado."""
    result = await service.upload_avatar(current_user.id, file)
    return result


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
async def remove_avatar(
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Remover avatar do usuário autenticado."""
    await service.remove_avatar(current_user.id)
    return None


@router.post("/me/banner", response_model=BannerUploadResponse)
async def upload_banner(
    file: UploadFile = File(...),
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Fazer upload de banner do usuário autenticado."""
    result = await service.upload_banner(current_user.id, file)
    return result


@router.delete("/me/banner", status_code=status.HTTP_204_NO_CONTENT)
async def remove_banner(
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Remover banner do usuário autenticado."""
    await service.remove_banner(current_user.id)
    return None


@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: PasswordChange,
    current_user: UserDB = Depends(get_current_user),
    service: ProfileService = Depends(get_profile_service),
):
    """Alterar senha do usuário autenticado."""
    await service.change_password(current_user.id, data)
    return None
