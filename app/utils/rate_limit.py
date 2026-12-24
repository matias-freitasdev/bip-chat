import os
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

    def reset(self) -> None:
        """Limpar todos os contadores (útil para testes)."""
        with self._lock:
            self._attempts.clear()

    def is_allowed(self, key: str) -> tuple[bool, int]:
        """Verifica se a chave pode fazer outra requisição.

        Retorna (allowed, retry_after_seconds).
        """
        now = time.time()
        with self._lock:
            # Remover tentativas fora da janela
            self._attempts[key] = [
                t for t in self._attempts[key] if now - t < self.window_seconds
            ]
            if len(self._attempts[key]) >= self.max_requests:
                oldest = min(self._attempts[key])
                retry_after = int(self.window_seconds - (now - oldest)) + 1
                if retry_after < 1:
                    retry_after = 1
                return False, retry_after
            self._attempts[key].append(now)
            return True, 0


# Instância global: máximo 10 tentativas por minuto por IP/chave
invite_code_rate_limiter = RateLimiter(max_requests=int(os.getenv("RATE_LIMIT_INVITE", "10")), window_seconds=60)


def check_invite_code_rate_limit(key: str) -> None:
    """Verificar rate limit para códigos de convite. Levanta HTTP 429 se excedido."""
    allowed, retry_after = invite_code_rate_limiter.is_allowed(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )


# Rate limiters para autenticação
# Login: 5 tentativas por minuto por IP+email
login_rate_limiter = RateLimiter(max_requests=int(os.getenv("RATE_LIMIT_LOGIN", "5")), window_seconds=60)
# Cadastro: 3 tentativas por minuto por IP
register_rate_limiter = RateLimiter(max_requests=int(os.getenv("RATE_LIMIT_REGISTER", "10")), window_seconds=60)
# Refresh: 10 tentativas por minuto por IP
refresh_rate_limiter = RateLimiter(max_requests=int(os.getenv("RATE_LIMIT_REFRESH", "10")), window_seconds=60)
# OAuth Google: limite por IP e ação (start/callback/exchange)
oauth_rate_limiter = RateLimiter(max_requests=int(os.getenv("RATE_LIMIT_OAUTH", "10")), window_seconds=60)


def check_login_rate_limit(ip: str, email: str) -> None:
    """Verificar rate limit para login. Levanta HTTP 429 se excedido."""
    # Por IP
    allowed, retry_after = login_rate_limiter.is_allowed(f"login:ip:{ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de login. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )
    # Por IP + email normalizado
    normalized_email = email.strip().lower()
    allowed, retry_after = login_rate_limiter.is_allowed(f"login:ip_email:{ip}:{normalized_email}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de login. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )


def check_register_rate_limit(ip: str) -> None:
    """Verificar rate limit para cadastro. Levanta HTTP 429 se excedido."""
    allowed, retry_after = register_rate_limiter.is_allowed(f"register:ip:{ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de cadastro. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )


def check_refresh_rate_limit(ip: str) -> None:
    """Verificar rate limit para refresh token. Levanta HTTP 429 se excedido."""
    allowed, retry_after = refresh_rate_limiter.is_allowed(f"refresh:ip:{ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas de renovação. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )


def check_oauth_rate_limit(ip: str, action: str) -> None:
    """Verificar rate limit dos endpoints OAuth. Levanta HTTP 429 se excedido."""
    allowed, retry_after = oauth_rate_limiter.is_allowed(f"oauth:{action}:ip:{ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Tente novamente mais tarde.",
            headers={"Retry-After": str(retry_after)},
        )


def reset_all_rate_limiters() -> None:
    """Resetar todos os rate limiters (útil para testes)."""
    invite_code_rate_limiter.reset()
    login_rate_limiter.reset()
    register_rate_limiter.reset()
    refresh_rate_limiter.reset()
    oauth_rate_limiter.reset()
