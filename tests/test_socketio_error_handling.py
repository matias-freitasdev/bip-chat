"""V2-3: erros internos do Socket.IO não podem vazar ao cliente."""

from app import socketio_server
from app.services.conversation import ConversationService
from tests.conftest import unique_email, unique_username


async def _register_and_login(client, prefix):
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
    return response.json()["access_token"], user_id


async def test_message_send_hides_internal_error(client, test_session, monkeypatch):
    token1, user1_id = await _register_and_login(client, "err_a")
    token2, user2_id = await _register_and_login(client, "err_b")
    headers1 = {"Authorization": f"Bearer {token1}"}
    headers2 = {"Authorization": f"Bearer {token2}"}

    response = await client.post(
        "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
    )
    friendship_id = response.json()["id"]
    await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    response = await client.post(
        "/conversations/", headers=headers1, json={"recipient_id": user2_id}
    )
    conversation_id = response.json()["id"]

    async def fake_get_session():
        yield test_session

    monkeypatch.setattr(socketio_server, "get_session", fake_get_session)

    async def fake_sio_get_session(sid):
        return {"user_id": user1_id}

    monkeypatch.setattr(socketio_server.sio, "get_session", fake_sio_get_session)

    async def boom(*args, **kwargs):
        raise RuntimeError("SQL interno secreto: relation users")

    monkeypatch.setattr(ConversationService, "send_message_with_status", boom)

    result = await socketio_server.message_send(
        "sid-test", {"conversation_id": conversation_id, "content": "oi"}
    )

    assert result["success"] is False
    assert result["error"]["code"] == "INTERNAL_ERROR"
    assert result["error"]["message"] == "Erro interno ao processar a mensagem."
    assert "secreto" not in str(result)
