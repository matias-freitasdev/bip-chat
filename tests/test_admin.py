"""Cobertura de autorização dos endpoints administrativos."""

import pytest

from app.routers import admin
from app.websocket.presence import ConnectionInfo, presence_manager
from tests.conftest import unique_email, unique_username


@pytest.fixture(autouse=True)
def _reset_admin_cooldown():
    admin._last_send.clear()
    yield
    admin._last_send.clear()


class FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


async def _create_user(client, prefix):
    email = unique_email(prefix)
    username = unique_username(prefix)
    response = await client.post(
        "/users/register",
        json={"username": username, "email": email, "password": "Str0ng!Pass"},
    )
    assert response.status_code == 201, response.text
    user_id = response.json()["id"]
    response = await client.post(
        "/users/login", data={"username": email, "password": "Str0ng!Pass"}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"id": user_id, "username": username, "email": email, "token": token}


async def _promote_to_admin(test_session, user_id):
    from app.models.user import User

    user = await test_session.get(User, user_id)
    user.is_admin = True
    test_session.add(user)
    await test_session.commit()


def _headers(user):
    return {"Authorization": f"Bearer {user['token']}"}


async def test_admin_endpoints_require_authentication(client):
    assert (await client.get("/admin/users/search?q=x")).status_code == 401
    assert (await client.post("/admin/toc-toc", json={"username": "x"})).status_code == 401


async def test_admin_endpoints_forbidden_for_regular_user(client):
    user = await _create_user(client, "admin_regular")
    headers = _headers(user)

    search = await client.get("/admin/users/search?q=admin", headers=headers)
    toc = await client.post("/admin/toc-toc", headers=headers, json={"username": "admin"})

    assert search.status_code == 403
    assert toc.status_code == 403


async def test_admin_search_works_for_admin(client, test_session):
    admin_user = await _create_user(client, "admin_ok")
    target = await _create_user(client, "admin_target")
    await _promote_to_admin(test_session, admin_user["id"])

    response = await client.get(
        f"/admin/users/search?q={target['username']}", headers=_headers(admin_user)
    )

    assert response.status_code == 200, response.text
    results = response.json()
    assert any(item["username"] == target["username"] for item in results)
    for item in results:
        assert set(item.keys()) == {"id", "username", "display_name", "is_online"}


async def test_admin_toc_toc_delivers_to_online_user(client, test_session):
    admin_user = await _create_user(client, "admin_toc")
    target = await _create_user(client, "toc_target")
    await _promote_to_admin(test_session, admin_user["id"])

    websocket = FakeWebSocket()
    await presence_manager.register(
        ConnectionInfo(
            connection_id="toc-test",
            user_id=target["id"],
            ws_type="notification",
            conversation_id=None,
            websocket=websocket,
        )
    )
    try:
        response = await client.post(
            "/admin/toc-toc",
            headers=_headers(admin_user),
            json={"username": target["username"]},
        )
    finally:
        await presence_manager.unregister("toc-test")

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "sent"
    assert any(event["type"] == "toc_toc" for event in websocket.sent)


async def test_admin_toc_toc_offline_unknown_and_cooldown(client, test_session):
    admin_user = await _create_user(client, "admin_toc2")
    target = await _create_user(client, "toc_offline")
    await _promote_to_admin(test_session, admin_user["id"])
    headers = _headers(admin_user)

    offline = await client.post(
        "/admin/toc-toc", headers=headers, json={"username": target["username"]}
    )
    assert offline.status_code == 200
    assert offline.json()["status"] == "offline"

    # Cooldown de 10 s por admin.
    cooldown = await client.post(
        "/admin/toc-toc", headers=headers, json={"username": target["username"]}
    )
    assert cooldown.status_code == 429

    admin._last_send.clear()
    unknown = await client.post(
        "/admin/toc-toc", headers=headers, json={"username": "nao_existe_xyz"}
    )
    assert unknown.status_code == 404
