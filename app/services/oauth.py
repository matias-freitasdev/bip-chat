"""Resolução de contas Bip para identidades Google."""

import re
import secrets

from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.oauth_identity import OAuthIdentity
from app.models.user import User
from app.repository.oauth_identity import OAuthIdentityRepository
from app.repository.user import UserRepository
from app.services.google_oauth import GOOGLE_PROVIDER


class OAuthAccountExistsError(Exception):
    """Já existe uma conta Bip com o e-mail da identidade Google."""


class OAuthIdentityConflictError(Exception):
    """Conflito de vínculo de identidade OAuth."""


class GoogleAccountService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.identity_repo = OAuthIdentityRepository(session)
        self.user_repo = UserRepository(session)

    async def resolve_or_create_google_user(self, identity: dict) -> User:
        subject = identity["subject"]
        email = identity["email"].strip().lower()

        existing_identity = await self.identity_repo.get_by_provider_subject(
            GOOGLE_PROVIDER,
            subject,
        )
        if existing_identity is not None:
            user = await self.user_repo.get_by_id(existing_identity.user_id)
            if user is None:
                raise OAuthIdentityConflictError("Usuário vinculado não existe")
            return user

        # Nunca vincular automaticamente apenas por e-mail coincidente.
        existing_user = await self.user_repo.get_by_email(email)
        if existing_user is not None:
            raise OAuthAccountExistsError("Conta com este e-mail já existe")

        return await self._create_user_with_identity(
            subject=subject,
            email=email,
            name=identity.get("name"),
        )

    async def _create_user_with_identity(
        self,
        *,
        subject: str,
        email: str,
        name: str | None,
    ) -> User:
        base_username = self._generate_username_base(email, name)
        display_name = self._sanitize_display_name(name)

        for attempt in range(8):
            username = self._candidate_username(base_username, attempt)
            user = User(
                username=username,
                email=email,
                hash_password=None,
                display_name=display_name,
                password_version=0,
            )
            identity = None
            try:
                self.session.add(user)
                await self.session.flush()
                identity = OAuthIdentity(
                    user_id=user.id,
                    provider=GOOGLE_PROVIDER,
                    provider_subject=subject,
                    provider_email=email,
                )
                self.session.add(identity)
                await self.session.commit()
                await self.session.refresh(user)
                return user
            except IntegrityError:
                await self.session.rollback()
                # Condição de corrida: identidade criada por outra requisição.
                raced_identity = await self.identity_repo.get_by_provider_subject(
                    GOOGLE_PROVIDER,
                    subject,
                )
                if raced_identity is not None:
                    raced_user = await self.user_repo.get_by_id(raced_identity.user_id)
                    if raced_user is not None:
                        return raced_user
                    raise OAuthIdentityConflictError("Usuário vinculado não existe")
                if await self.user_repo.get_by_email(email) is not None:
                    raise OAuthAccountExistsError("Conta com este e-mail já existe")
                if attempt >= 4 and await self.user_repo.get_by_username(username) is None:
                    raise OAuthIdentityConflictError("Não foi possível criar usuário")

        raise OAuthIdentityConflictError("Não foi possível gerar username único")

    @staticmethod
    def _generate_username_base(email: str, name: str | None) -> str:
        local = email.split("@", 1)[0].lower()
        raw = re.sub(r"[^a-z0-9._-]", "", local)
        if len(raw) < 5:
            fallback = re.sub(r"[^a-z0-9._-]", "", (name or "").lower())
            source = raw + fallback
            raw = source if len(source) >= 5 else (source + "usuario")
        raw = raw.strip("._-") or "usuario"
        if len(raw) < 5:
            raw = (raw + "usuario")[:20]
        return raw[:20]

    @staticmethod
    def _candidate_username(base: str, attempt: int) -> str:
        if attempt == 0 and len(base) >= 5:
            return base[:30]
        suffix = secrets.token_hex(2)
        max_base = 30 - len(suffix) - 1
        return f"{base[:max_base]}_{suffix}"

    @staticmethod
    def _sanitize_display_name(name: str | None) -> str | None:
        if not isinstance(name, str):
            return None
        cleaned = "".join(
            ch for ch in name.strip()
            if ch not in "<>" and ord(ch) >= 32
        ).strip()
        if not cleaned:
            return None
        return cleaned[:50]
