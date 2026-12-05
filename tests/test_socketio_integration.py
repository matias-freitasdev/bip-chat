import pytest
from app.main import app, socket_app

def test_fastapi_app_preserved():
    assert hasattr(app, "dependency_overrides")

def test_socket_app_exists():
    assert socket_app is not None

def test_health_route_registered():
    paths = [getattr(r, "path", None) for r in app.router.routes]
    assert "/health" in paths
