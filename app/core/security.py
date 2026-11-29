import os
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from dotenv import load_dotenv
from jose import JWTError, jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database.database import get_session
from app.models.user import User as UserDB
from app.repository.user import UserRepository


SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("SECRET_KEY environment variable is required")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

ph = PasswordHasher()


async def get_password_hash(password: str) -> str:
    return ph.hash(password)


async def verify_password(plain_password: str, hash_password) -> bool:
    try:
        return ph.verify(hash_password, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


async def create_access_token(
    email: str,
    password_version: int = 0,
    expires_delta: timedelta | None = None,
) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode = {
        "sub": email,
        "exp": expire,
        "type": "access",
        "password_version": password_version,
    }
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def create_refresh_token(
    email: str,
    password_version: int = 0,
    expires_delta: timedelta | None = None,
) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    )
    to_encode = {
        "sub": email,
        "exp": expire,
        "type": "refresh",
        "password_version": password_version,
    }
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def verify_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None


async def validate_token_password_version(
    token: str,
    session: AsyncSession,
) -> UserDB | None:
    """Validar token JWT e verificar password_version contra o banco.

    Retorna o usuário se o token for válido e a versão bater.
    Retorna None se o token for inválido, expirado, ou a versão não corresponder.
    """
    payload = await verify_token(token)
    if payload is None:
        return None

    email: str | None = payload.get("sub")
    if email is None:
        return None

    user = await UserRepository(session).get_by_email(email)
    if user is None:
        return None

    token_password_version = payload.get("password_version")
    if token_password_version is None or token_password_version != user.password_version:
        return None

    # Apenas tokens de tipo "access" autenticam requisições REST e WebSockets.
    # Refresh tokens nunca devem ser aceitos aqui.
    token_type = payload.get("type")
    if token_type != "access":
        return None

    return user


async def refresh_token(token: str, session: AsyncSession) -> str | None:
    payload = await verify_token(token)
    if not payload or payload.get("type") != "refresh":
        return None

    email = payload.get("sub")
    if not email:
        return None

    user = await UserRepository(session).get_by_email(email)
    if user is None:
        return None

    # Rejeitar refresh tokens emitidos antes de uma alteração de senha
    token_password_version = payload.get("password_version")
    if token_password_version is None or token_password_version != user.password_version:
        return None

    return await create_access_token(email, password_version=user.password_version)


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> UserDB:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não foi possível validar as credenciais",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user = await validate_token_password_version(token, session)
    if user is None:
        raise credentials_exception

    return user
