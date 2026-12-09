from datetime import UTC, datetime
from typing import Optional

from fastapi import HTTPException, status

from app.core.security import get_password_hash, verify_password
from app.models.user import User as UserDB
from app.repository.friendship import FriendshipRepository
from app.repository.profile import ProfileRepository
from app.repository.user import UserRepository
from app.schemas.profile import (
    ProfileRead,
    ProfileUpdate,
    PasswordChange,
    ProfileColorRequest,
    ProfileColorResponse,
)
from app.utils.upload import remove_file, save_avatar, save_banner


# Catálogo de molduras permitidas. Identificadores válidos são validados
# no backend para evitar que o cliente envie valores arbitrários.
ALLOWED_FRAMES: dict[str, dict[str, str]] = {
    "dinosaur": {
        "name": "Dinossauro",
        "description": "Moldura simpática com pontas verdes ao redor do avatar.",
    },
    None: {
        "name": "Nenhuma",
        "description": "Avatar sem moldura.",
    },
}

# Catálogo de cores predefinidas para o perfil.
ALLOWED_COLOR_PRESETS: dict[str, str] = {
    "#3B7A57": "Verde Bip",
    "#3498db": "Azul",
    "#9b59b6": "Roxo",
    "#e74c3c": "Vermelho",
    "#f39c12": "Laranja",
    "#2c3e50": "Cinza Escuro",
}

DEFAULT_PROFILE_COLOR = "#3B7A57"


def is_valid_color(profile_color: str | None) -> bool:
    """Retorna True se a cor é None (padrão) ou um código hexadecimal válido."""
    if profile_color is None:
        return True
    import re
    return bool(re.match(r"^#[0-9A-Fa-f]{6}$", profile_color))


def is_valid_frame(frame_id: str | None) -> bool:
    """Retorna True se o identificador da moldura pertence ao catálogo permitido."""
    return frame_id is None or frame_id in ALLOWED_FRAMES


class ProfileService:

    def __init__(
        self,
        profile_repo: ProfileRepository,
        user_repo: UserRepository,
        friendship_repo: FriendshipRepository,
    ):
        self.profile_repo = profile_repo
        self.user_repo = user_repo
        self.friendship_repo = friendship_repo
        self.session = profile_repo.session

    # ------------------------------------------------------------------
    # Perfil público / próprio
    # ------------------------------------------------------------------

    async def get_my_profile(self, current_user_id: int) -> ProfileRead:
        """Obter o próprio perfil do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )
        return self._build_profile_read(user, current_user_id, is_own=True)

    async def get_user_profile(self, user_id: int, current_user_id: int) -> ProfileRead:
        """Obter perfil de outro usuário (público, sem dados sensíveis)."""
        user = await self.profile_repo.get_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )
        is_own = user_id == current_user_id
        return self._build_profile_read(user, current_user_id, is_own=is_own)

    def _build_profile_read(
        self,
        user: UserDB,
        current_user_id: int,
        is_own: bool,
    ) -> ProfileRead:
        """Construir ProfileRead a partir do modelo User."""
        created_at_str = str(user.created_at) if user.created_at else None
        return ProfileRead(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            bio=user.bio,
            custom_status=user.custom_status,
            avatar_url=user.avatar_url,
            banner_url=user.banner_url,
            frame_id=user.frame_id,
            profile_color=user.profile_color,
            created_at=created_at_str,
            is_friend=False,
            friendship_status="none" if not is_own else "own",
        )

    # ------------------------------------------------------------------
    # Atualização de perfil
    # ------------------------------------------------------------------

    async def update_my_profile(
        self,
        current_user_id: int,
        data: ProfileUpdate,
    ) -> ProfileRead:
        """Atualizar informações do próprio perfil."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        user = await self.profile_repo.update_profile(
            user,
            display_name=data.display_name,
            bio=data.bio,
            custom_status=data.custom_status,
        )
        return self._build_profile_read(user, current_user_id, is_own=True)

    # ------------------------------------------------------------------
    # Avatar
    # ------------------------------------------------------------------

    async def upload_avatar(
        self,
        current_user_id: int,
        file,
    ) -> dict:
        """Fazer upload de avatar do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        old_avatar_url = user.avatar_url

        # 1. Salvar a nova imagem primeiro
        avatar_url = await save_avatar(file, current_user_id)

        try:
            # 2. Atualizar a referência no banco
            user = await self.profile_repo.update_avatar_url(user, avatar_url)
        except Exception:
            # Banco falhou: remover o novo arquivo e preservar o antigo
            await remove_file(avatar_url)
            raise

        # 3. Somente depois remover a imagem antiga
        if old_avatar_url:
            await remove_file(old_avatar_url)

        return {"avatar_url": avatar_url}

    async def remove_avatar(self, current_user_id: int) -> None:
        """Remover avatar do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        if user.avatar_url:
            await remove_file(user.avatar_url)

        await self.profile_repo.update_avatar_url(user, None)

    # ------------------------------------------------------------------
    # Banner
    # ------------------------------------------------------------------

    async def upload_banner(
        self,
        current_user_id: int,
        file,
    ) -> dict:
        """Fazer upload de banner do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        old_banner_url = user.banner_url

        # 1. Salvar a nova imagem primeiro
        banner_url = await save_banner(file, current_user_id)

        try:
            # 2. Atualizar a referência no banco
            user = await self.profile_repo.update_banner_url(user, banner_url)
        except Exception:
            # Banco falhou: remover o novo arquivo e preservar o antigo
            await remove_file(banner_url)
            raise

        # 3. Somente depois remover a imagem antiga
        if old_banner_url:
            await remove_file(old_banner_url)

        return {"banner_url": banner_url}

    async def remove_banner(self, current_user_id: int) -> None:
        """Remover banner do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        if user.banner_url:
            await remove_file(user.banner_url)

        await self.profile_repo.update_banner_url(user, None)

    # ------------------------------------------------------------------
    # Molduras de perfil
    # ------------------------------------------------------------------

    async def apply_frame(
        self,
        current_user_id: int,
        frame_id: str | None,
    ) -> dict:
        """Aplicar (ou remover) uma moldura de perfil do usuário autenticado.

        O identificador da moldura é validado contra o catálogo permitido
        antes de ser persistido. Valores arbitrários são rejeitados.
        """
        if not is_valid_frame(frame_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Identificador de moldura inválido.",
            )

        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        await self.profile_repo.update_frame_id(user, frame_id)

        frame_info = ALLOWED_FRAMES.get(frame_id, ALLOWED_FRAMES[None])
        return {"frame_id": frame_id, "frame_name": frame_info["name"]}

    async def remove_frame(self, current_user_id: int) -> dict:
        """Remover a moldura de perfil do usuário autenticado."""
        return await self.apply_frame(current_user_id, None)

    # ------------------------------------------------------------------
    # Cor de perfil
    # ------------------------------------------------------------------

    async def apply_profile_color(
        self,
        current_user_id: int,
        profile_color: str | None,
    ) -> ProfileColorResponse:
        """Aplicar ou remover a cor do perfil do usuário autenticado.

        A cor é validada como código hexadecimal (#RRGGBB) antes de ser
        persistida. Valores arbitrários são rejeitados.
        """
        if not is_valid_color(profile_color):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cor inválida. Use o formato hexadecimal (ex: #3B7A57).",
            )

        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        await self.profile_repo.update_profile_color(user, profile_color)

        return ProfileColorResponse(profile_color=profile_color)

    async def remove_profile_color(self, current_user_id: int) -> ProfileColorResponse:
        """Restaurar a cor padrão do perfil do usuário autenticado."""
        return await self.apply_profile_color(current_user_id, None)

    # ------------------------------------------------------------------
    # Alteração de senha
    # ------------------------------------------------------------------

    async def change_password(
        self,
        current_user_id: int,
        data: PasswordChange,
    ) -> None:
        """Alterar senha do usuário autenticado."""
        user = await self.profile_repo.get_by_id(current_user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        # Verificar senha atual
        if not user.hash_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Usuário não possui senha cadastrada",
            )

        if not await verify_password(data.current_password, user.hash_password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Senha atual incorreta",
            )

        # Validar nova senha (diferente da atual)
        if data.new_password == data.current_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A nova senha deve ser diferente da atual",
            )

        # Hash da nova senha
        new_hash = await get_password_hash(data.new_password)

        # Incrementar versão de senha para invalidar JWTs emitidos anteriormente
        user.password_version = (user.password_version or 0) + 1

        await self.profile_repo.update_password(user, new_hash)
