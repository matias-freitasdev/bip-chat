"""Etapa 3: tickets e tokens não podem aparecer completos em logs."""

import io
import logging

from app.core.log_redaction import REDACTED, RedactSecretsFilter, redact_secrets


def test_redact_query_credentials():
    assert (
        redact_secrets("/ws/notifications?ticket=abc123")
        == f"/ws/notifications?ticket={REDACTED}"
    )
    assert (
        redact_secrets("/ws/conversations/1?token=jwt.abc.def&x=1")
        == f"/ws/conversations/1?token={REDACTED}&x=1"
    )
    assert (
        redact_secrets("Authorization: Bearer abc.def-ghi")
        == f"Authorization: Bearer {REDACTED}"
    )


def test_redact_oauth_credentials():
    text = (
        "/auth/google/callback?code=abc123&state=xyz789&id_token=jwt.valor&"
        "oauth_code=handoff&client_secret=segredo"
    )
    redacted = redact_secrets(text)
    for secret in ("abc123", "xyz789", "jwt.valor", "handoff", "segredo"):
        assert secret not in redacted
    assert redacted.count(REDACTED) == 5


def test_redact_preserves_normal_text():
    assert redact_secrets("texto normal sem segredo") == "texto normal sem segredo"
    assert redact_secrets("ticket_id=5") == "ticket_id=5"
    assert redact_secrets("status_code=200") == "status_code=200"
    assert redact_secrets("error_code=invalid") == "error_code=invalid"
    assert redact_secrets(None) is None


def test_filter_redacts_uvicorn_access_record():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    logger = logging.getLogger("test.redaction.uvicorn")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.addFilter(RedactSecretsFilter())

    logger.info(
        '%s - "WebSocket %s" [accepted]',
        "127.0.0.1:1234",
        "/ws/notifications?ticket=segredo123",
    )

    output = stream.getvalue()
    assert "segredo123" not in output
    assert REDACTED in output
    assert "127.0.0.1:1234" in output


def test_filter_handles_dict_args_and_no_args():
    record = logging.LogRecord(
        "x",
        logging.INFO,
        __file__,
        1,
        "msg %(path)s",
        ({"path": "/a?ticket=zzz"},),
        None,
    )
    RedactSecretsFilter().filter(record)
    assert "zzz" not in record.getMessage()
    assert REDACTED in record.getMessage()

    plain = logging.LogRecord("x", logging.INFO, __file__, 1, "sem args", None, None)
    assert RedactSecretsFilter().filter(plain) is True
    assert plain.getMessage() == "sem args"
