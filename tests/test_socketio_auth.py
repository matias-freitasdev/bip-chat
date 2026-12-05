import pytest
from app.socketio_server import sio

def test_connect_handler_registered():
    handlers = getattr(sio, "handlers", {}) or {}
    ns_handlers = handlers.get("/", {}) if isinstance(handlers, dict) else {}
    assert "connect" in ns_handlers