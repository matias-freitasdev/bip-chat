"""Stores efêmeros e de uso único para o fluxo OAuth.

Assim como os tickets de WebSocket, os valores são aleatórios e só ficam
armazenados em memória como hash SHA-256. Este desenho assume instância única
do backend (Render free).
"""

import hashlib
import secrets
import time
from dataclasses import dataclass

from app.core.config import settings


def digest_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class OAuthStateRecord:
    nonce: str
    code_verifier: str
    redirect_uri: str
    browser_binding_hash: str
    expires_at: float


@dataclass(frozen=True)
class OAuthHandoffRecord:
    user_id: int
    password_version: int
    expires_at: float


class OAuthStateStore:
    def __init__(self, ttl_seconds: int | None = None):
        self._ttl = ttl_seconds
        self._records: dict[str, OAuthStateRecord] = {}

    @property
    def ttl_seconds(self) -> int:
        return self._ttl if self._ttl is not None else settings.OAUTH_STATE_TTL_SECONDS

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [key for key, record in self._records.items() if record.expires_at <= now]
        for key in expired:
            self._records.pop(key, None)

    def issue(
        self,
        state: str,
        nonce: str,
        code_verifier: str,
        redirect_uri: str,
        browser_binding: str,
    ) -> None:
        self._purge()
        self._records[digest_secret(state)] = OAuthStateRecord(
            nonce=nonce,
            code_verifier=code_verifier,
            redirect_uri=redirect_uri,
            browser_binding_hash=digest_secret(browser_binding),
            expires_at=time.monotonic() + self.ttl_seconds,
        )

    def consume(self, state: str | None) -> OAuthStateRecord | None:
        """Consome o state de forma atômica (uso único)."""
        if not state:
            return None
        record = self._records.pop(digest_secret(state), None)
        if record is None or record.expires_at <= time.monotonic():
            return None
        return record

    def clear(self) -> None:
        self._records.clear()


class OAuthHandoffStore:
    def __init__(self, ttl_seconds: int | None = None):
        self._ttl = ttl_seconds
        self._records: dict[str, OAuthHandoffRecord] = {}

    @property
    def ttl_seconds(self) -> int:
        return self._ttl if self._ttl is not None else settings.OAUTH_HANDOFF_TTL_SECONDS

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [key for key, record in self._records.items() if record.expires_at <= now]
        for key in expired:
            self._records.pop(key, None)

    def issue(self, user_id: int, password_version: int = 0) -> str:
        self._purge()
        raw = secrets.token_urlsafe(32)
        self._records[digest_secret(raw)] = OAuthHandoffRecord(
            user_id=user_id,
            password_version=password_version,
            expires_at=time.monotonic() + self.ttl_seconds,
        )
        return raw

    def consume(self, raw: str | None) -> OAuthHandoffRecord | None:
        """Consome o código de handoff de forma atômica (uso único)."""
        if not raw:
            return None
        record = self._records.pop(digest_secret(raw), None)
        if record is None or record.expires_at <= time.monotonic():
            return None
        return record

    def clear(self) -> None:
        self._records.clear()


oauth_state_store = OAuthStateStore()
oauth_handoff_store = OAuthHandoffStore()
