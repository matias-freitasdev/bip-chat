import pytest

from app.services import friendship as friendship_module
from tests.conftest import unique_email, unique_username

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_name, password="Str0ng!Pass"):
    email = unique_email(base_name)
    username = unique_username(base_name)
    resp = await client.post(
        "/users/register",
        json={"username": username, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["id"]
    resp = await client.post(
        "/users/login", data={"username": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}, user_id


def _events(calls, event_type):
    return [c for c in calls if c["type"] == event_type]


async def test_friendship_events_are_emitted_in_real_time(client, monkeypatch):
    """Pedido, recusa, aceite, remoção e cancelamento devem emitir eventos."""
    calls = []

    async def fake_emit(event, data=None, to=None, **kwargs):
        if event == "notification:new" and isinstance(data, dict):
            calls.append(
                {
                    "type": data.get("type"),
                    "data": data.get("data") or {},
                    "to": to,
                }
            )

    monkeypatch.setattr(friendship_module.sio, "emit", fake_emit)

    headers1, user1_id = await _auth_header(client, "rt_event_a")
    headers2, user2_id = await _auth_header(client, "rt_event_b")

    # 1) Pedido chega para o destinatário
    resp = await client.post(
        "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
    )
    assert resp.status_code == 201, resp.text
    friendship_id = resp.json()["id"]

    received = _events(calls, "friend_request_received")
    assert len(received) == 1
    assert received[0]["to"] == f"user:{user2_id}"
    assert received[0]["data"]["friendship_id"] == friendship_id

    # 2) Recusa avisa o remetente
    resp = await client.post(f"/friendships/{friendship_id}/decline", headers=headers2)
    assert resp.status_code == 204, resp.text
    declined = _events(calls, "friend_request_declined")
    assert len(declined) == 1
    assert declined[0]["to"] == f"user:{user1_id}"
    assert declined[0]["data"]["friendship_id"] == friendship_id

    # 3) Aceite avisa o remetente
    resp = await client.post(
        "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
    )
    assert resp.status_code == 201, resp.text
    friendship_id = resp.json()["id"]
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, resp.text
    accepted = _events(calls, "friend_request_accepted")
    assert len(accepted) == 1
    assert accepted[0]["to"] == f"user:{user1_id}"
    assert accepted[0]["data"]["friendship_id"] == friendship_id

    # 4) Remoção avisa o outro usuário
    resp = await client.delete(f"/friendships/{friendship_id}/remove", headers=headers1)
    assert resp.status_code == 204, resp.text
    removed = _events(calls, "friend_removed")
    assert len(removed) == 1
    assert removed[0]["to"] == f"user:{user2_id}"
    assert removed[0]["data"]["friendship_id"] == friendship_id

    # 5) Cancelamento avisa o destinatário
    resp = await client.post(
        "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
    )
    assert resp.status_code == 201, resp.text
    friendship_id = resp.json()["id"]
    resp = await client.delete(f"/friendships/{friendship_id}/cancel", headers=headers1)
    assert resp.status_code == 204, resp.text
    cancelled = _events(calls, "friend_request_cancelled")
    assert len(cancelled) == 1
    assert cancelled[0]["to"] == f"user:{user2_id}"
    assert cancelled[0]["data"]["friendship_id"] == friendship_id
