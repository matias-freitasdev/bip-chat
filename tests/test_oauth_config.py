"""Testes de validação de FRONTEND_BASE_URL e ambiente de produção."""

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings, settings, validate_frontend_base_url
from app.routers import oauth as oauth_router


def _settings(**overrides):
    values = {
        "_env_file": None,
        "TESTING": False,
        "ENV": "development",
        "FRONTEND_BASE_URL": "http://127.0.0.1:8080",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8080",
        "http://localhost:8080",
        "https://bip-chat.netlify.app",
        "https://bip-chat.netlify.app/",
    ],
)
def test_development_preserves_local_http_and_https(url):
    assert _settings(ENV="development", FRONTEND_BASE_URL=url).FRONTEND_BASE_URL == url


@pytest.mark.parametrize("env", ["production", "PRODUCTION", " prod "])
def test_production_accepts_https_public_host(env):
    configured = _settings(
        ENV=env,
        FRONTEND_BASE_URL="https://bip-chat.netlify.app",
    )
    assert configured.is_production is True
    assert configured.FRONTEND_BASE_URL == "https://bip-chat.netlify.app"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8080",
        "http://localhost:8080",
        "https://localhost:8080",
        "https://app.localhost",
        "https://127.0.0.1",
        "https://[::1]",
        "https://0.0.0.0",
        "http://bip-chat.netlify.app",
    ],
)
def test_production_rejects_local_or_non_https_frontend(url):
    with pytest.raises(ValidationError):
        _settings(ENV="production", FRONTEND_BASE_URL=url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
        "ftp://example.com",
        "//example.com",
        "https://user:pass@example.com",
        "https://exa mple.com",
        "https://example.com:99999",
        "https://",
    ],
)
@pytest.mark.parametrize("production", [False, True])
def test_invalid_frontend_url_is_rejected(url, production):
    with pytest.raises(ValueError):
        validate_frontend_base_url(url, production=production)


def test_router_rejects_localhost_config_in_production_runtime(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "https://api.example/callback")
    monkeypatch.setattr(settings, "TESTING", False)
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "FRONTEND_BASE_URL", "http://127.0.0.1:8080")

    with pytest.raises(HTTPException) as exc:
        oauth_router._ensure_google_configured()
    assert exc.value.status_code == 503

    monkeypatch.setattr(settings, "FRONTEND_BASE_URL", "https://bip-chat.netlify.app")
    oauth_router._ensure_google_configured()
