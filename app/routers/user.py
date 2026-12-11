from fastapi import APIRouter, Depends, HTTPException, status, Header, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user, refresh_token
from app.database.database import get_session
from app.models.user import User as UserDB
from app.repository.user import UserRepository
from app.schemas.user import CreateUser, LoginUser, PublicUserRead, TokenResponse, UserRead, UserSearchRead
from app.services.user import UserService
from app.utils.rate_limit import check_login_rate_limit, check_register_rate_limit, check_refresh_rate_limit
from app.websocket.presence import presence_manager

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(session: AsyncSession = Depends(get_session)) -> UserService:
    return UserService(UserRepository(session))


@router.post("/register", response_model=UserRead, status_code=201)
async def register(request: Request, user_in: CreateUser, service: UserService = Depends(get_user_service)):
    client_ip = request.client.host if request.client else "unknown"
    check_register_rate_limit(client_ip)
    return await service.register(user_in)


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    service: UserService = Depends(get_user_service),
):
    client_ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_ip, form_data.username)
    # Use form_data.username as the identifier (could be email or username)
    # The service._authenticate_user will normalize and search properly
    user_in = LoginUser(email=form_data.username, password=form_data.password)
    return await service.login(user_in)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    request: Request,
    authorization: str | None = Header(None, alias="Authorization"),
    session: AsyncSession = Depends(get_session),
):
    """Renovar access token a partir de um refresh token válido."""
    client_ip = request.client.host if request.client else "unknown"
    check_refresh_rate_limit(client_ip)

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token não fornecido",
            headers={"WWW-Authenticate": "Bearer"},
        )
    refresh_token_value = authorization[len("Bearer "):]

    result = await refresh_token(refresh_token_value, session)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_access_token, new_refresh_token = result

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
    )


@router.get("/{user_id}/presence")
async def get_presence(user_id: int, current_user: UserDB = Depends(get_current_user)):
    return {"user_id": user_id, "online": presence_manager.is_online(user_id)}


@router.get("", response_model=list[PublicUserRead])
async def list_users(
    current_user: UserDB = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    users = await service.repository.get_all()
    return [PublicUserRead.model_validate(u) for u in users]


@router.get("/me-profile", response_model=UserRead)
async def me_profile(current_user: UserDB = Depends(get_current_user)):
    return UserRead.model_validate(current_user)


@router.get("/search", response_model=list[UserSearchRead])
async def search_users(
    q: str,
    current_user: UserDB = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    users = await service.search_users(q)
    return [UserSearchRead.model_validate(u) for u in users]
