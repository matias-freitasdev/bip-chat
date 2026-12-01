"""Rate limiter simples para proteção contra adivinhação de códigos de convite.

Usa dicionário em memória com timestamps. Não é distribuído, mas protege
contra tentativas excessivas de adivinhação em uma única instância do servidor.
"""

import time
from collections import defaultdict
from threading import Lock

from fastapi import HTTPException, status


class RateLimiter:
    """Rate limiter baseado em janela deslizante simples."""

    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def is_allowed(self, key: str) -> bool:
        """Verifica se a chave pode fazer outra requisição."""
        now = time.time()
        with self._lock:
            # Remover tentativas fora da janela
            self._attempts[key] = [
                t for t in self._attempts[key] if now - t < self.window_seconds
            ]
            if len(self._attempts[key]) >= self.max_requests:
                return False
            self._attempts[key].append(now)
            return True


# Instância global: máximo 10 tentativas por minuto por IP/chave
invite_code_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


def check_invite_code_rate_limit(key: str) -> None:
    """Verificar rate limit para códigos de convite. Levanta HTTP 429 se excedido."""
    if not invite_code_rate_limiter.is_allowed(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Tente novamente mais tarde.",
        )
