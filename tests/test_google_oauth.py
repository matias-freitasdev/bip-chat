"""Testes do login com Google OAuth 2.0 (etapas 1-5 do SDD)."""

import base64
import hashlib
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt, jwk
from sqlmodel import select

from app.core.config import settings
from app.models.oauth_identity import OAuthIdentity
from app.models.user import User
from app.services import google_oauth
from app.utils.oauth_stores import (
    OAuthHandoffStore,
    OAuthStateStore,
    digest_secret,
    oauth_handoff_store,
    oauth_state_store,
)
from tests.conftest import unique_email, unique_username


def _make_rsa_key():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    public_jwk = jwk.construct(public_pem, algorithm="RS256").to_dict()
    public_jwk["kid"] = "test-kid"
    public_jwk["use"] = "sig"
    return private_pem, public_jwk


PRIVATE_PEM, PUBLIC_JWK = _make_rsa_key()
TEST_CLIENT_ID = "test-google-client-id"
TEST_REDIRECT_URI = "http://test/auth/google/callback"
TEST_FRONTEND = "http://frontend.test"


def _sign_id_token(claims: dict, private_pem: str = PRIVATE_PEM, kid: str = "test-kid") -> str:
    return jwt.encode(claims, private_pem, algorithm="RS256", headers={"kid": kid})


def _valid_claims(nonce: str, **overrides) -> dict:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": TEST_CLIENT_ID,
        "sub": "google-sub-123",
        "email": "novo.google@example.com",
        "email_verified": True,
        "name": "Novo Google",
        "nonce": nonce,
        "iat": now - 10,
        "exp": now + 3600,
    }
    claims.update(overrides)
    return claims


@pytest.fixture
def google_settings(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", TEST_CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", TEST_REDIRECT_URI)
    monkeypatch.setattr(settings, "FRONTEND_BASE_URL", TEST_FRONTEND)
    google_oauth.clear_jwks_cache()
    oauth_state_store.clear()
    oauth_handoff_store.clear()
    yield
    google_oauth.clear_jwks_cache()
    oauth_state_store.clear()
    oauth_handoff_store.clear()


@pytest.fixture
def mock_google(monkeypatch, google_settings):
    state = {
        "token_calls": [],
        "jwks_calls": 0,
        "id_token_factory": None,
        "token_error": None,
        "jwks_error": None,
    }

    async def fake_post_form(url, form):
        state["token_calls"].append((url, form))
        if state["token_error"] is not None:
            raise state["token_error"]
        id_token = state["id_token_factory"]() if state["id_token_factory"] else _sign_id_token(
            _valid_claims("nonce-default")
        )
        return {"access_token": "google-access-discarded", "id_token": id_token}

    async def fake_get_json(url):
        state["jwks_calls"] += 1
        if state["jwks_error"] is not None:
            raise state["jwks_error"]
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_post_form", fake_post_form)
    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    return state


async def _start_flow(client) -> tuple[str, str]:
    response = await client.get("/auth/google/start", follow_redirects=False)
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    state = query["state"][0]
    return state, location


def _record_nonce(state: str) -> str:
    return oauth_state_store._records[digest_secret(state)].nonce


def _callback_url(code="google-code", state="state") -> str:
    return f"/auth/google/callback?code={code}&state={state}"


def _redirect_query(response) -> dict:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(response.headers["location"]).query)
    return {key: values[0] for key, values in query.items()}


# ---------------------------------------------------------------------------
# Stores efêmeros
# ---------------------------------------------------------------------------

def test_state_store_single_use_and_hashed():
    store = OAuthStateStore(ttl_seconds=60)
    store.issue("state-raw", "nonce", "verifier", "http://cb", "binding")
    assert "state-raw" not in store._records
    digest_secret("state-raw") in store._records

    record = store.consume("state-raw")
    assert record is not None
    assert record.nonce == "nonce"
    assert record.code_verifier == "verifier"
    assert store.consume("state-raw") is None


def test_state_store_expires_and_concurrent_consumption():
    expired = OAuthStateStore(ttl_seconds=0)
    expired.issue("s", "n", "v", "http://cb", "b")
    assert expired.consume("s") is None

    store = OAuthStateStore(ttl_seconds=60)
    store.issue("s", "n", "v", "http://cb", "b")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: store.consume("s"), range(2)))
    assert sum(1 for result in results if result is not None) == 1


def test_handoff_store_single_use_hashed_and_expires():
    store = OAuthHandoffStore(ttl_seconds=60)
    code = store.issue(user_id=7, password_version=2)
    assert code not in store._records
    entry = store.consume(code)
    assert entry is not None
    assert entry.user_id == 7
    assert entry.password_version == 2
    assert store.consume(code) is None

    expiring = OAuthHandoffStore(ttl_seconds=0)
    code = expiring.issue(user_id=1)
    assert expiring.consume(code) is None


# ---------------------------------------------------------------------------
# Validação do ID Token
# ---------------------------------------------------------------------------

async def _validate(claims, monkeypatch):
    async def fake_get_json(url):
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()
    return await google_oauth.validate_google_id_token(
        _sign_id_token(claims),
        expected_nonce="nonce-ok",
    )


@pytest.mark.asyncio
async def test_valid_id_token_returns_identity(monkeypatch, google_settings):
    identity = await _validate(_valid_claims("nonce-ok"), monkeypatch)
    assert identity == {
        "subject": "google-sub-123",
        "email": "novo.google@example.com",
        "name": "Novo Google",
    }


def _at_hash(access_token: str) -> str:
    digest = hashlib.sha256(access_token.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest[: len(digest) // 2]).rstrip(b"=").decode("ascii")


@pytest.mark.asyncio
async def test_id_token_at_hash_valid_with_access_token(monkeypatch, google_settings):
    access_token = "google-access-token-valid"
    claims = {**_valid_claims("nonce-ok"), "at_hash": _at_hash(access_token)}

    async def fake_get_json(url):
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()
    identity = await google_oauth.validate_google_id_token(
        _sign_id_token(claims),
        "nonce-ok",
        access_token=access_token,
    )
    assert identity["subject"] == "google-sub-123"


@pytest.mark.asyncio
async def test_id_token_at_hash_mismatch_is_rejected(monkeypatch, google_settings):
    claims = {**_valid_claims("nonce-ok"), "at_hash": _at_hash("expected-token")}

    async def fake_get_json(url):
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()
    with pytest.raises(google_oauth.InvalidGoogleTokenError):
        await google_oauth.validate_google_id_token(
            _sign_id_token(claims),
            "nonce-ok",
            access_token="different-token",
        )


@pytest.mark.asyncio
async def test_id_token_at_hash_without_access_token_is_rejected(
    monkeypatch,
    google_settings,
):
    claims = {**_valid_claims("nonce-ok"), "at_hash": _at_hash("access-token-present")}

    async def fake_get_json(url):
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()
    with pytest.raises(google_oauth.InvalidGoogleTokenError):
        await google_oauth.validate_google_id_token(
            _sign_id_token(claims),
            "nonce-ok",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "overrides",
    [
        {"iss": "https://evil.example"},
        {"aud": "other-client"},
        {"nonce": "wrong"},
        {"email_verified": False},
        {"email_verified": "true"},
        {"sub": ""},
        {"sub": "x" * 256},
        {"email": ""},
        {"exp": int(time.time()) - 10},
        {"iat": int(time.time()) + 3600},
        {"iat": None},
        {"azp": "other-client"},
    ],
)
async def test_invalid_id_token_claims_are_rejected(monkeypatch, google_settings, overrides):
    claims = {**_valid_claims("nonce-ok"), **overrides}
    with pytest.raises(google_oauth.InvalidGoogleTokenError):
        await _validate(claims, monkeypatch)


@pytest.mark.asyncio
async def test_id_token_rejects_wrong_algorithm_and_bad_signature(monkeypatch, google_settings):
    async def fake_get_json(url):
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()

    hs_token = jwt.encode(
        _valid_claims("nonce-ok"),
        "symmetric-secret",
        algorithm="HS256",
        headers={"kid": "test-kid"},
    )
    with pytest.raises(google_oauth.InvalidGoogleTokenError):
        await google_oauth.validate_google_id_token(hs_token, "nonce-ok")

    other_pem, _ = _make_rsa_key()
    bad_signature = _sign_id_token(_valid_claims("nonce-ok"), private_pem=other_pem)
    with pytest.raises(google_oauth.InvalidGoogleTokenError):
        await google_oauth.validate_google_id_token(bad_signature, "nonce-ok")


@pytest.mark.asyncio
async def test_id_token_unknown_kid_refreshes_jwks_and_handles_unavailable(
    monkeypatch,
    google_settings,
):
    calls = {"count": 0}

    async def fake_get_json(url):
        calls["count"] += 1
        if calls["count"] == 1:
            return {"keys": [{**PUBLIC_JWK, "kid": "old-kid"}]}
        return {"keys": [PUBLIC_JWK]}

    monkeypatch.setattr(google_oauth, "_http_get_json", fake_get_json)
    google_oauth.clear_jwks_cache()

    identity = await google_oauth.validate_google_id_token(
        _sign_id_token(_valid_claims("nonce-ok")),
        "nonce-ok",
    )
    assert identity["subject"] == "google-sub-123"
    assert calls["count"] == 2

    async def unavailable(url):
        raise google_oauth.GoogleUnavailableError("down")

    monkeypatch.setattr(google_oauth, "_http_get_json", unavailable)
    google_oauth.clear_jwks_cache()
    with pytest.raises(google_oauth.GoogleUnavailableError):
        await google_oauth.validate_google_id_token(
            _sign_id_token(_valid_claims("nonce-ok")),
            "nonce-ok",
        )


# ---------------------------------------------------------------------------
# Endpoints e fluxo completo
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_redirects_to_google_with_pkce_state_nonce(client, mock_google):
    response = await client.get("/auth/google/start", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith(settings.GOOGLE_AUTH_ENDPOINT)
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    assert query["client_id"] == [TEST_CLIENT_ID]
    assert query["redirect_uri"] == [TEST_REDIRECT_URI]
    assert query["response_type"] == ["code"]
    assert "openid" in query["scope"][0]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"][0]
    assert query["state"][0]
    assert query["nonce"][0]
    assert query["access_type"] == ["online"]

    set_cookie = response.headers.get("set-cookie", "")
    assert "bip_oauth_binding=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie or "samesite=lax" in set_cookie.lower()


@pytest.mark.asyncio
async def test_google_login_new_user_full_flow_and_websocket_compat(
    client,
    mock_google,
    monkeypatch,
    test_session,
):
    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, email="novo.google@example.com")
    )

    callback = await client.get(_callback_url(state=state), follow_redirects=False)
    assert callback.status_code == 302
    params = _redirect_query(callback)
    assert "oauth_code" in params
    assert "access_token" not in callback.headers["location"]
    handoff = params["oauth_code"]

    exchanged = await client.post("/auth/google/exchange", json={"code": handoff})
    assert exchanged.status_code == 200, exchanged.text
    tokens = exchanged.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    # Handoff é de uso único.
    replay = await client.post("/auth/google/exchange", json={"code": handoff})
    assert replay.status_code == 400

    # JWT compatível com REST.
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    profile = await client.get("/users/me-profile", headers=headers)
    assert profile.status_code == 200
    data = profile.json()
    assert data["email"] == "novo.google@example.com"
    assert data["display_name"] == "Novo Google"
    assert len(data["username"]) >= 5

    # Refresh continua funcionando.
    refreshed = await client.post(
        "/users/refresh",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert refreshed.status_code == 200

    # WebSocket ticket aceita o access token emitido via Google.
    ticket = await client.post("/ws/tickets", headers=headers)
    assert ticket.status_code == 200
    assert ticket.json()["ticket"]

    # Login tradicional por senha não deve explodir para usuário sem senha.
    password_login = await client.post(
        "/users/login",
        data={"username": "novo.google@example.com", "password": "Str0ng!Pass"},
    )
    assert password_login.status_code == 401

    # PKCE verifier foi enviado na troca do code.
    assert mock_google["token_calls"]
    _, form = mock_google["token_calls"][0]
    assert form["code"] == "google-code"
    assert form["code_verifier"]
    assert form["client_secret"] == "test-secret"

    # Não há tokens Google persistidos no modelo/claims do usuário.
    assert "google-access-discarded" not in profile.text

    # O vínculo mínimo é persistido e o usuário Google não tem senha local.
    identities = (await test_session.exec(select(OAuthIdentity))).all()
    assert len(identities) == 1
    identity = identities[0]
    assert identity.user_id == data["id"]
    assert identity.provider == "google"
    assert identity.provider_subject == "google-sub-123"
    assert identity.provider_email == "novo.google@example.com"
    user = await test_session.get(User, data["id"])
    assert user is not None
    assert user.hash_password is None


@pytest.mark.asyncio
async def test_google_callback_validates_at_hash_with_token_access_token(client, mock_google):
    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        {
            **_valid_claims(nonce, sub="at-hash-sub", email="at.hash@example.com"),
            "at_hash": _at_hash("google-access-discarded"),
        }
    )
    callback = await client.get(_callback_url(state=state), follow_redirects=False)
    assert "oauth_code" in _redirect_query(callback)


@pytest.mark.asyncio
async def test_google_login_existing_identity_returns_same_user(client, mock_google):
    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, sub="same-sub", email="same@example.com")
    )
    first = await client.get(_callback_url(state=state), follow_redirects=False)
    first_code = _redirect_query(first)["oauth_code"]
    first_tokens = await client.post("/auth/google/exchange", json={"code": first_code})
    assert first_tokens.status_code == 200
    h1 = {"Authorization": f"Bearer {first_tokens.json()['access_token']}"}
    id1 = (await client.get("/users/me-profile", headers=h1)).json()["id"]

    state2, _ = await _start_flow(client)
    nonce2 = _record_nonce(state2)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce2, sub="same-sub", email="changed@example.com")
    )
    second = await client.get(_callback_url(state=state2), follow_redirects=False)
    second_code = _redirect_query(second)["oauth_code"]
    second_tokens = await client.post("/auth/google/exchange", json={"code": second_code})
    assert second_tokens.status_code == 200
    h2 = {"Authorization": f"Bearer {second_tokens.json()['access_token']}"}
    id2 = (await client.get("/users/me-profile", headers=h2)).json()["id"]
    assert id1 == id2


@pytest.mark.asyncio
async def test_existing_local_email_is_not_auto_linked(client, mock_google):
    email = unique_email("local.account")
    username = unique_username("localacct")
    register = await client.post(
        "/users/register",
        json={"username": username, "email": email, "password": "Str0ng!Pass"},
    )
    assert register.status_code == 201

    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, sub="new-sub-local-email", email=email)
    )
    callback = await client.get(_callback_url(state=state), follow_redirects=False)
    assert _redirect_query(callback) == {"oauth_error": "account_exists"}

    # Login local continua funcionando.
    login = await client.post(
        "/users/login",
        data={"username": email, "password": "Str0ng!Pass"},
    )
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_cancel_error_does_not_create_account(client, mock_google):
    state, _ = await _start_flow(client)
    callback = await client.get(
        f"/auth/google/callback?error=access_denied&state={state}",
        follow_redirects=False,
    )
    assert _redirect_query(callback) == {"oauth_error": "cancelled"}


@pytest.mark.asyncio
async def test_cancel_error_requires_valid_state_and_binding(client, mock_google):
    # State inexistente.
    response = await client.get(
        "/auth/google/callback?error=access_denied&state=state-invalido",
        follow_redirects=False,
    )
    assert _redirect_query(response) == {"oauth_error": "invalid_request"}

    # State válido sem cookie de associação.
    state, _ = await _start_flow(client)
    client.cookies.clear()
    response = await client.get(
        f"/auth/google/callback?error=access_denied&state={state}",
        follow_redirects=False,
    )
    assert _redirect_query(response) == {"oauth_error": "invalid_request"}

    # State válido com cookie de associação divergente.
    state, _ = await _start_flow(client)
    response = await client.get(
        f"/auth/google/callback?error=access_denied&state={state}",
        headers={"Cookie": "bip_oauth_binding=cookie-errado"},
        follow_redirects=False,
    )
    assert _redirect_query(response) == {"oauth_error": "invalid_request"}


@pytest.mark.asyncio
async def test_start_requires_google_configuration(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    response = await client.get("/auth/google/start", follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["detail"] == "Login com Google indisponível no momento."


@pytest.mark.asyncio
async def test_invalid_state_cookie_replay_and_provider_failures(client, mock_google):
    # Callback sem state.
    response = await client.get("/auth/google/callback?code=x", follow_redirects=False)
    assert _redirect_query(response) == {"oauth_error": "invalid_request"}

    # State válido mas sem cookie de binding.
    state, _ = await _start_flow(client)
    client.cookies.clear()
    response = await client.get(_callback_url(state=state), follow_redirects=False)
    assert _redirect_query(response) == {"oauth_error": "invalid_request"}

    # Reutilização de state.
    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, sub="replay-sub", email="replay@example.com")
    )
    first = await client.get(_callback_url(state=state), follow_redirects=False)
    assert "oauth_code" in _redirect_query(first)
    # Como o state foi consumido, o replay falha mesmo com cookie presente.
    replay = await client.get(_callback_url(state=state), follow_redirects=False)
    assert _redirect_query(replay) == {"oauth_error": "invalid_request"}

    # Google indisponível.
    state, _ = await _start_flow(client)
    mock_google["token_error"] = google_oauth.GoogleUnavailableError("down")
    response = await client.get(_callback_url(state=state), follow_redirects=False)
    assert _redirect_query(response) == {"oauth_error": "google_unavailable"}
    mock_google["token_error"] = None

    # Token de identidade inválido.
    state, _ = await _start_flow(client)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims("nonce-errado", sub="bad-sub", email="bad@example.com")
    )
    response = await client.get(_callback_url(state=state), follow_redirects=False)
    assert _redirect_query(response) == {"oauth_error": "oauth_failed"}


@pytest.mark.asyncio
async def test_username_collision_and_short_local_part(client, mock_google):
    existing_username = f"col_{uuid.uuid4().hex[:8]}"
    assert 5 <= len(existing_username) <= 20
    existing_email = unique_email("colisao_existing")
    await client.post(
        "/users/register",
        json={
            "username": existing_username,
            "email": existing_email,
            "password": "Str0ng!Pass",
        },
    )

    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    local_part_email = f"{existing_username}@example.com"
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, sub="collision-sub", email=local_part_email)
    )
    callback = await client.get(_callback_url(state=state), follow_redirects=False)
    code = _redirect_query(callback)["oauth_code"]
    exchanged = await client.post("/auth/google/exchange", json={"code": code})
    assert exchanged.status_code == 200
    token = exchanged.json()["access_token"]
    profile = await client.get(
        "/users/me-profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile.status_code == 200
    assert profile.json()["username"] != existing_username

    state, _ = await _start_flow(client)
    nonce = _record_nonce(state)
    mock_google["id_token_factory"] = lambda: _sign_id_token(
        _valid_claims(nonce, sub="short-sub", email="a@b.co", name="A")
    )
    callback = await client.get(_callback_url(state=state), follow_redirects=False)
    code = _redirect_query(callback)["oauth_code"]
    exchanged = await client.post("/auth/google/exchange", json={"code": code})
    assert exchanged.status_code == 200
    token = exchanged.json()["access_token"]
    profile = await client.get(
        "/users/me-profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile.status_code == 200
    assert len(profile.json()["username"]) >= 5


@pytest.mark.asyncio
async def test_exchange_invalid_code_and_rate_limit(client, mock_google):
    response = await client.post("/auth/google/exchange", json={"code": "nao-existe"})
    assert response.status_code == 400

    # Restaura o limite após o teste para não afetar outros cenários.
    from app.utils.rate_limit import oauth_rate_limiter
    original_max = oauth_rate_limiter.max_requests
    oauth_rate_limiter.reset()
    oauth_rate_limiter.max_requests = 1
    try:
        first = await client.post("/auth/google/exchange", json={"code": "nao-existe"})
        second = await client.post("/auth/google/exchange", json={"code": "nao-existe"})
        assert first.status_code == 400
        assert second.status_code == 429
    finally:
        oauth_rate_limiter.max_requests = original_max
