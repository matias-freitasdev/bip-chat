"""Endpoints de login com Google OAuth 2.0."""

import logging
import secrets
import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings, validate_frontend_base_url
from app.core.security import create_access_token, create_refresh_token
from app.database.database import get_session
from app.repository.user import UserRepository
from app.schemas.oauth import OAuthExchangeRequest
from app.schemas.user import TokenResponse
from app.services.google_oauth import (
    GoogleUnavailableError,
    InvalidGoogleTokenError,
    build_authorization_url,
    create_code_challenge,
    exchange_authorization_code,
    generate_browser_binding,
    generate_code_verifier,
    generate_nonce,
    generate_state,
    validate_google_id_token,
)
from app.services.oauth import (
    GoogleAccountService,
    OAuthAccountExistsError,
    OAuthIdentityConflictError,
)
from app.utils.oauth_stores import (
    digest_secret,
    oauth_handoff_store,
    oauth_state_store,
)
from app.utils.rate_limit import check_oauth_rate_limit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google", tags=["oauth"])

_COOKIE_NAME = "bip_oauth_binding"
_COOKIE_PATH = "/auth/google"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _ensure_google_configured() -> None:
    configured = bool(
        settings.GOOGLE_CLIENT_ID
        and settings.GOOGLE_CLIENT_SECRET
        and settings.GOOGLE_REDIRECT_URI
        and settings.FRONTEND_BASE_URL
    )
    if configured:
        try:
            validate_frontend_base_url(
                settings.FRONTEND_BASE_URL,
                production=settings.is_production,
            )
        except ValueError:
            configured = False
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login com Google indisponível no momento.",
        )


def _cookie_secure() -> bool:
    return settings.GOOGLE_REDIRECT_URI.lower().startswith("https://")


def _frontend_redirect_url(**params: str) -> str:
    base = settings.FRONTEND_BASE_URL.strip()
    parts = urllib.parse.urlsplit(base)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query.extend(params.items())
    path = parts.path or "/"
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, path, urllib.parse.urlencode(query), "")
    )


def _clear_binding_cookie(response: RedirectResponse) -> None:
    response.delete_cookie(
        key=_COOKIE_NAME,
        path=_COOKIE_PATH,
        secure=_cookie_secure(),
        httponly=True,
        samesite="lax",
    )


def _redirect_error(error_code: str) -> RedirectResponse:
    response = RedirectResponse(
        _frontend_redirect_url(oauth_error=error_code),
        status_code=status.HTTP_302_FOUND,
    )
    _clear_binding_cookie(response)
    return response


@router.get("/start")
async def google_start(request: Request):
    check_oauth_rate_limit(_client_ip(request), "start")
    _ensure_google_configured()

    state = generate_state()
    nonce = generate_nonce()
    code_verifier = generate_code_verifier()
    code_challenge = create_code_challenge(code_verifier)
    browser_binding = generate_browser_binding()

    oauth_state_store.issue(
        state=state,
        nonce=nonce,
        code_verifier=code_verifier,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
        browser_binding=browser_binding,
    )

    authorization_url = build_authorization_url(
        state=state,
        nonce=nonce,
        code_challenge=code_challenge,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
    )
    response = RedirectResponse(authorization_url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key=_COOKIE_NAME,
        value=browser_binding,
        max_age=settings.OAUTH_STATE_TTL_SECONDS,
        path=_COOKIE_PATH,
        secure=_cookie_secure(),
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    check_oauth_rate_limit(_client_ip(request), "callback")

    binding = request.cookies.get(_COOKIE_NAME)
    record = oauth_state_store.consume(state)

    if not state or not binding or record is None:
        return _redirect_error("invalid_request")

    if not secrets.compare_digest(
        digest_secret(binding),
        record.browser_binding_hash,
    ):
        return _redirect_error("invalid_request")

    if error:
        return _redirect_error(
            "cancelled" if error == "access_denied" else "oauth_failed"
        )

    if not code:
        return _redirect_error("invalid_request")

    try:
        _ensure_google_configured()
        token_payload = await exchange_authorization_code(
            code=code,
            code_verifier=record.code_verifier,
            redirect_uri=record.redirect_uri,
        )
        identity = await validate_google_id_token(
            token_payload["id_token"],
            expected_nonce=record.nonce,
            access_token=token_payload.get("access_token"),
        )
    except GoogleUnavailableError:
        return _redirect_error("google_unavailable")
    except InvalidGoogleTokenError:
        return _redirect_error("oauth_failed")
    except HTTPException:
        return _redirect_error("google_unavailable")
    except Exception:
        logger.warning("Falha inesperada no callback OAuth Google", exc_info=False)
        return _redirect_error("oauth_failed")

    try:
        user = await GoogleAccountService(session).resolve_or_create_google_user(
            identity
        )
    except OAuthAccountExistsError:
        return _redirect_error("account_exists")
    except OAuthIdentityConflictError:
        return _redirect_error("account_conflict")
    except Exception:
        logger.warning("Falha ao resolver conta Google", exc_info=False)
        return _redirect_error("oauth_failed")

    handoff_code = oauth_handoff_store.issue(
        user_id=user.id,
        password_version=user.password_version or 0,
    )
    response = RedirectResponse(
        _frontend_redirect_url(oauth_code=handoff_code),
        status_code=status.HTTP_302_FOUND,
    )
    _clear_binding_cookie(response)
    return response


@router.post("/exchange", response_model=TokenResponse)
async def google_exchange(
    request: Request,
    payload: OAuthExchangeRequest,
    session: AsyncSession = Depends(get_session),
):
    check_oauth_rate_limit(_client_ip(request), "exchange")

    entry = oauth_handoff_store.consume(payload.code)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Código de autenticação inválido ou expirado.",
        )

    user = await UserRepository(session).get_by_id(entry.user_id)
    if (
        user is None
        or not user.email
        or (user.password_version or 0) != entry.password_version
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Código de autenticação inválido ou expirado.",
        )

    return TokenResponse(
        access_token=await create_access_token(
            user.email,
            password_version=user.password_version or 0,
        ),
        refresh_token=await create_refresh_token(
            user.email,
            password_version=user.password_version or 0,
        ),
        token_type="bearer",
    )
