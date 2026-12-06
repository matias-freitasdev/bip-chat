import pytest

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


async def _conversation_between_friends(client):
    headers1, user1_id = await _auth_header(client, "idem1")
    headers2, user2_id = await _auth_header(client, "idem2")

    resp = await client.post(
        "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
    )
    assert resp.status_code == 201, resp.text
    friendship_id = resp.json()["id"]
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, resp.text

    resp = await client.post(
        "/conversations/", headers=headers1, json={"recipient_id": user2_id}
    )
    assert resp.status_code == 201, resp.text
    return headers1, headers2, resp.json()["id"]


async def test_same_client_request_id_does_not_duplicate_message(client):
    headers1, _, conversation_id = await _conversation_between_friends(client)
    payload = {"content": "envio único", "client_request_id": "idem-key-1"}

    first = await client.post(
        f"/conversations/{conversation_id}/messages", headers=headers1, json=payload
    )
    second = await client.post(
        f"/conversations/{conversation_id}/messages", headers=headers1, json=payload
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] == second.json()["id"]

    listing = await client.get(
        f"/conversations/{conversation_id}/messages", headers=headers1
    )
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert listing.json()[0]["content"] == "envio único"


async def test_different_client_request_ids_create_distinct_messages(client):
    headers1, _, conversation_id = await _conversation_between_friends(client)

    first = await client.post(
        f"/conversations/{conversation_id}/messages",
        headers=headers1,
        json={"content": "primeira", "client_request_id": "idem-key-a"},
    )
    second = await client.post(
        f"/conversations/{conversation_id}/messages",
        headers=headers1,
        json={"content": "segunda", "client_request_id": "idem-key-b"},
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] != second.json()["id"]

    listing = await client.get(
        f"/conversations/{conversation_id}/messages", headers=headers1
    )
    assert len(listing.json()) == 2
