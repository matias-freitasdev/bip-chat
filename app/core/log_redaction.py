"""Redação de credenciais em logs.

Tickets de WebSocket e tokens nunca devem aparecer completos em logs de
acesso, erro ou observabilidade. O filtro atua no registro antes da
formatação, cobrindo qualquer handler ligado aos loggers instalados.
"""

import logging
import re

REDACTED = "[REDACTED]"

_SECRET_QUERY = re.compile(
    r"((?<![A-Za-z0-9_])(?:ticket|token|access_token|refresh_token|oauth_code|"
    r"code|state|id_token|client_secret|code_verifier|code_challenge)=)"
    r"[^&\s\"']+",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def redact_secrets(value):
    """Substituir valores de ticket/token preservando o restante do texto."""
    if not isinstance(value, str):
        return value
    redacted = _SECRET_QUERY.sub(rf"\1{REDACTED}", value)
    return _BEARER.sub(rf"\1{REDACTED}", redacted)


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_secrets(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(redact_secrets(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {
                key: redact_secrets(value) for key, value in record.args.items()
            }
        return True


def install_log_redaction() -> None:
    """Instalar o filtro nos loggers do Uvicorn e no root (idempotente)."""
    target = RedactSecretsFilter()
    for name in ("", "uvicorn", "uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactSecretsFilter) for f in logger.filters):
            logger.addFilter(target)
        for handler in logger.handlers:
            if not any(isinstance(f, RedactSecretsFilter) for f in handler.filters):
                handler.addFilter(target)
