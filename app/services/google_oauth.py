"""Integração com Google OAuth 2.0 usando apenas a biblioteca padrão para HTTP.

Implementa Authorization Code Flow com PKCE S256, troca server-side do code e
validação local do ID Token com JWKS. Nenhum token do Google é persistido.
"""

import asyncio
import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from jose import JWTError, jwt

from app.core.config import settings

GOOGLE_PROVIDER = "google"
ALLOWED_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
_ALLOWED_ALGORITHM = "RS256"
_MAX_RESPONSE_BYTES = 1024 * 1024

_jwks_cache: dict = {"keys": None, "expires_at": 0.0, "forced_at": None}


class GoogleOAuthError(Exception):
    """Erro base do fluxo Google."""


class GoogleUnavailableError(GoogleOAuthError):
    """Falha de comunicação ou resposta inválida do provedor."""


class InvalidGoogleTokenError(GoogleOAuthError):
    """ID Token ou dados de identidade inválidos."""


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def generate_nonce() -> str:
    return secrets.token_urlsafe(32)


def generate_browser_binding() -> str:
    return secrets.token_urlsafe(32)


def generate_code_verifier() -> str:
    return secrets.token_urlsafe(64)


def create_code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_authorization_url(
    state: str,
    nonce: str,
    code_challenge: str,
    redirect_uri: str,
) -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{settings.GOOGLE_AUTH_ENDPOINT}?{urllib.parse.urlencode(params)}"


def _request_json_sync(
    url: str,
    *,
    data: bytes | None = None,
    method: str = "GET",
    timeout: int,
) -> dict:
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
            if len(raw) > _MAX_RESPONSE_BYTES:
                raise GoogleUnavailableError("Resposta do Google excedeu o limite")
            payload = json.loads(raw.decode("utf-8"))
    except GoogleUnavailableError:
        raise
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise GoogleUnavailableError("Falha ao comunicar com o Google") from exc
    if not isinstance(payload, dict):
        raise GoogleUnavailableError("Resposta inválida do Google")
    return payload


async def _http_get_json(url: str) -> dict:
    return await asyncio.to_thread(
        _request_json_sync,
        url,
        method="GET",
        timeout=settings.GOOGLE_HTTP_TIMEOUT_SECONDS,
    )


async def _http_post_form(url: str, form: dict) -> dict:
    encoded = urllib.parse.urlencode(form).encode("utf-8")
    return await asyncio.to_thread(
        _request_json_sync,
        url,
        data=encoded,
        method="POST",
        timeout=settings.GOOGLE_HTTP_TIMEOUT_SECONDS,
    )


async def exchange_authorization_code(
    code: str,
    code_verifier: str,
    redirect_uri: str,
) -> dict:
    form = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    try:
        payload = await _http_post_form(settings.GOOGLE_TOKEN_ENDPOINT, form)
    except GoogleUnavailableError:
        raise
    if not isinstance(payload.get("id_token"), str) or not payload["id_token"]:
        raise InvalidGoogleTokenError("Resposta do token endpoint sem id_token")
    return payload


def _clear_jwks_cache() -> None:
    _jwks_cache["keys"] = None
    _jwks_cache["expires_at"] = 0.0
    _jwks_cache["forced_at"] = None


async def _get_google_jwks(force_refresh: bool = False) -> list[dict]:
    now = time.monotonic()
    keys = _jwks_cache.get("keys")
    expires_at = float(_jwks_cache.get("expires_at") or 0.0)
    if not force_refresh and keys is not None and now < expires_at:
        return keys

    # Em refresh forçado (kid desconhecido), evita chamadas em excesso.
    forced_at = _jwks_cache.get("forced_at")
    if force_refresh and forced_at is not None and now - float(forced_at) < 30:
        if keys is not None:
            return keys

    payload = await _http_get_json(settings.GOOGLE_JWKS_URI)
    raw_keys = payload.get("keys")
    if not isinstance(raw_keys, list) or not raw_keys:
        raise GoogleUnavailableError("JWKS inválido do Google")
    valid_keys = [
        key for key in raw_keys
        if isinstance(key, dict) and key.get("kty") == "RSA" and isinstance(key.get("kid"), str)
    ]
    if not valid_keys:
        raise GoogleUnavailableError("JWKS sem chaves RSA válidas")

    _jwks_cache["keys"] = valid_keys
    _jwks_cache["expires_at"] = time.monotonic() + max(1, settings.GOOGLE_JWKS_CACHE_SECONDS)
    if force_refresh:
        _jwks_cache["forced_at"] = time.monotonic()
    return valid_keys


def _find_jwk(keys: list[dict], kid: str) -> dict | None:
    for key in keys:
        if key.get("kid") == kid:
            use = key.get("use")
            if use is None or use == "sig":
                return key
    return None


def _validate_claims(id_token: str, claims: dict, expected_nonce: str) -> dict:
    now = int(time.time())

    issuer = claims.get("iss")
    if issuer not in ALLOWED_ISSUERS:
        raise InvalidGoogleTokenError("Issuer inválido")

    audience = claims.get("aud")
    if isinstance(audience, list):
        if settings.GOOGLE_CLIENT_ID not in audience:
            raise InvalidGoogleTokenError("Audience inválida")
    elif audience != settings.GOOGLE_CLIENT_ID:
        raise InvalidGoogleTokenError("Audience inválida")

    azp = claims.get("azp")
    if azp is not None and azp != settings.GOOGLE_CLIENT_ID:
        raise InvalidGoogleTokenError("Authorized party inválido")

    iat = claims.get("iat")
    if isinstance(iat, bool) or not isinstance(iat, (int, float)):
        raise InvalidGoogleTokenError("iat ausente ou inválido")
    if iat > now + 60:
        raise InvalidGoogleTokenError("iat no futuro")

    exp = claims.get("exp")
    if isinstance(exp, bool) or not isinstance(exp, (int, float)) or exp <= now:
        raise InvalidGoogleTokenError("Token expirado")

    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce, expected_nonce):
        raise InvalidGoogleTokenError("Nonce inválido")

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise InvalidGoogleTokenError("sub ausente ou inválido")

    email = claims.get("email")
    if not isinstance(email, str) or not email.strip() or len(email) > 254:
        raise InvalidGoogleTokenError("E-mail inválido")

    if claims.get("email_verified") is not True:
        raise InvalidGoogleTokenError("E-mail não verificado")

    name = claims.get("name")
    if name is not None and not isinstance(name, str):
        raise InvalidGoogleTokenError("Nome inválido")

    return {
        "subject": subject.strip(),
        "email": email.strip().lower(),
        "name": name.strip() if isinstance(name, str) else None,
    }


async def validate_google_id_token(
    id_token: str,
    expected_nonce: str,
    access_token: str | None = None,
) -> dict:
    if not id_token or not settings.GOOGLE_CLIENT_ID:
        raise InvalidGoogleTokenError("Configuração ou token ausente")

    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError as exc:
        raise InvalidGoogleTokenError("Cabeçalho JWT inválido") from exc

    if header.get("alg") != _ALLOWED_ALGORITHM:
        raise InvalidGoogleTokenError("Algoritmo não permitido")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise InvalidGoogleTokenError("kid ausente")

    try:
        keys = await _get_google_jwks(force_refresh=False)
        jwk = _find_jwk(keys, kid)
        if jwk is None:
            keys = await _get_google_jwks(force_refresh=True)
            jwk = _find_jwk(keys, kid)
    except GoogleOAuthError:
        raise
    except Exception as exc:
        raise GoogleUnavailableError("Falha ao obter JWKS") from exc

    if jwk is None:
        raise InvalidGoogleTokenError("Chave de assinatura desconhecida")

    try:
        claims = jwt.decode(
            id_token,
            jwk,
            algorithms=[_ALLOWED_ALGORITHM],
            audience=settings.GOOGLE_CLIENT_ID,
            options={"verify_iss": False},
            access_token=access_token,
        )
    except (JWTError, ValueError, TypeError) as exc:
        raise InvalidGoogleTokenError("Token de identidade inválido") from exc

    if not isinstance(claims, dict):
        raise InvalidGoogleTokenError("Claims inválidos")
    return _validate_claims(id_token, claims, expected_nonce)


def clear_jwks_cache() -> None:
    """Limpar cache de JWKS (usado por testes)."""
    _clear_jwks_cache()
