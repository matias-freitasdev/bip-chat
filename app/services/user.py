from app.core.exceptions import EmailAlreadyExistsError, InvalidCredentialsError, UsernameAlreadyExistsError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    get_password_hash,
    verify_password,
)
from app.models.user import User
from app.repository.user import UserRepository
from app.schemas.user import CreateUser, LoginUser, TokenResponse, UserRead

# DUMMY_HASH removed - use a runtime-generated hash for constant-time validation


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self.repository = repository

    async def register(self, user_in: CreateUser) -> UserRead:
        email = self._normalize_email(user_in.email)

        if await self.repository.get_by_email(email):
            raise EmailAlreadyExistsError("E-mail já cadastrado")

        if await self.repository.get_by_username(user_in.username.strip()):
            raise UsernameAlreadyExistsError("Usuário já existe")

        new_user = User(
            username=user_in.username.strip(),
            email=email,
            hash_password=await get_password_hash(user_in.password),
        )
        created_user = await self.repository.create(new_user)
        return UserRead.model_validate(created_user)

    async def search_users(self, query: str, limit: int = 10):
        """Buscar usuários por username ou e-mail."""
        users = await self.repository.search_users(query, limit=limit)
        return [UserRead.model_validate(u) for u in users]

    async def login(self, user_in: LoginUser) -> TokenResponse:
        user = await self._authenticate_user(user_in.email, user_in.password)
        subject = user.email

        return TokenResponse(
            access_token=await create_access_token(
                subject, password_version=user.password_version
            ),
            refresh_token=await create_refresh_token(
                subject, password_version=user.password_version
            ),
            token_type="bearer",
        )

    async def _authenticate_user(self, raw_email: str, password: str) -> User:
        # Try to find user by normalized email first
        normalized_email = self._normalize_email(raw_email)
        user = await self.repository.get_by_email(normalized_email)

        # If not found by email, try by username (preserve original case)
        if not user:
            user = await self.repository.get_by_username(raw_email.strip())

        if not user:
            raise InvalidCredentialsError("E-mail ou senha inválidos")

        # Usuários criados via OAuth podem não possuir senha local.
        if not user.hash_password:
            raise InvalidCredentialsError("E-mail ou senha inválidos")

        is_valid_password = await verify_password(password, user.hash_password)

        if not is_valid_password:
            raise InvalidCredentialsError("E-mail ou senha inválidos")

        if hasattr(user, "is_active") and not user.is_active:
            raise InvalidCredentialsError("Conta inativa")

        return user

    @staticmethod
    def _normalize_email(email: str) -> str:
        return email.strip().lower()