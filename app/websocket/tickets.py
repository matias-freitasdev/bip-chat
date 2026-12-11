"""Tickets efêmeros e de uso único para autenticar WebSockets.

O JWT principal não deve viajar em URL. O cliente autenticado (header
Authorization) troca o access token por um ticket de curta duração, consumido
no handshake do WebSocket. O ticket não contém o JWT e não pode ser reutilizado.
"""

import hashlib
import secrets
import time
from dataclasses import dataclass

from app.core.config import settings


@dataclass(frozen=True)
class WsTicket:
    user_id: int
    password_version: int
    expires_at: float


class WsTicketStore:
    def __init__(self, ttl_seconds: int | None = None):
        self._ttl = ttl_seconds
        self._tickets: dict[str, WsTicket] = {}

    @property
    def ttl_seconds(self) -> int:
        return self._ttl if self._ttl is not None else settings.WS_TICKET_TTL_SECONDS

    @staticmethod
    def _digest(raw: str) -> str:
        # Guarda apenas o hash: um dump de memória não revela tickets válidos.
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [key for key, ticket in self._tickets.items() if ticket.expires_at <= now]
        for key in expired:
            self._tickets.pop(key, None)

    def issue(self, user_id: int, password_version: int = 0) -> str:
        self._purge()
        raw = secrets.token_urlsafe(32)
        self._tickets[self._digest(raw)] = WsTicket(
            user_id=user_id,
            password_version=password_version,
            expires_at=time.monotonic() + self.ttl_seconds,
        )
        return raw

    def consume(self, raw: str | None) -> WsTicket | None:
        """Consome o ticket de forma atômica (uso único)."""
        if not raw:
            return None
        entry = self._tickets.pop(self._digest(raw), None)
        if entry is None or entry.expires_at <= time.monotonic():
            return None
        return entry

    def clear(self) -> None:
        self._tickets.clear()


ws_ticket_store = WsTicketStore()
