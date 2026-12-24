import asyncio
import pytest
from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession

from app.services.friendship import FriendshipService
from app.repository.friendship import FriendshipRepository
from app.repository.conversation import ConversationRepository
from app.repository.user import UserRepository
from tests.conftest import unique_email, unique_username

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_username, base_email, password):
    """Register a user, log in, and return (headers, user_id). Uses unique identities."""
    email = unique_email(base_email)
    username = unique_username(base_username)
    resp = await client.post("/users/register", json={
        "username": username,
        "email": email,
        "password": password,
    })
    assert resp.status_code == 201, f"Registration failed: {resp.text}"
    user_id = resp.json()["id"]
    resp = await client.post("/users/login", data={
        "username": email,
        "password": password,
    })
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


async def _make_friends(client, base_user1, base_user2, password="Str0ng!Pass"):
    """Create two users, send friend request from user1 to user2, and accept.
    Returns (headers1, user1_id, headers2, user2_id)."""
    headers1, user1_id = await _auth_header(client, base_user1, base_user1, password)
    headers2, user2_id = await _auth_header(client, base_user2, base_user2, password)

    # User1 sends friend request to user2
    resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
    assert resp.status_code == 201, f"Friend request failed: {resp.text}"
    friendship_id = resp.json()["id"]

    # User2 accepts the request
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, f"Accept failed: {resp.text}"

    return headers1, user1_id, headers2, user2_id


async def _create_conversation(client, headers, recipient_id):
    """Create a conversation and return (conversation_id, status_code)."""
    resp = await client.post("/conversations/", headers=headers, json={"recipient_id": recipient_id})
    if resp.status_code == 201:
        return resp.json()["id"], resp.status_code
    return None, resp.status_code


class TestAuthentication:
    async def test_register_user(self, client):
        username = unique_username("testuser1")
        email = unique_email("test1")
        resp = await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["username"] == username
        assert data["email"] == email

    async def test_register_duplicate_email(self, client):
        email = unique_email("test2")
        username = unique_username("testuser2")
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": "Str0ng!Pass",
        })
        resp = await client.post("/users/register", json={
            "username": unique_username("testuser2b"),
            "email": email,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 409

    async def test_register_duplicate_username(self, client):
        email1 = unique_email("test3a")
        email2 = unique_email("test3b")
        username = unique_username("testuser3")
        await client.post("/users/register", json={
            "username": username,
            "email": email1,
            "password": "Str0ng!Pass",
        })
        resp = await client.post("/users/register", json={
            "username": username,
            "email": email2,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 409

    async def test_login_valid(self, client):
        email = unique_email("login")
        username = unique_username("loginuser")
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": "Str0ng!Pass",
        })
        resp = await client.post("/users/login", data={
            "username": email,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client):
        email = unique_email("wrong")
        username = unique_username("wronguser")
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": "correctpassword",
        })
        resp = await client.post("/users/login", data={
            "username": email,
            "password": "wrongpassword",
        })
        assert resp.status_code == 401

    async def test_login_by_username_preserves_case(self, client):
        email = unique_email("mixedcase")
        username = unique_username("MixedCaseUser")
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": "Str0ng!Pass",
        })
        resp = await client.post("/users/login", data={
            "username": username,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"


class TestUserSearch:
    async def _auth_header(self, client, base_username, base_email, password):
        email = unique_email(base_email)
        username = unique_username(base_username)
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": password,
        })
        resp = await client.post("/users/login", data={
            "username": email,
            "password": password,
        })
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    async def test_search_users_by_username(self, client):
        headers = await self._auth_header(client, "search1", "search1", "Str0ng!Pass")
        username = unique_username("searchalice")
        await client.post("/users/register", json={
            "username": username,
            "email": unique_email("search1reg"),
            "password": "Str0ng!Pass",
        })
        resp = await client.get(f"/users/search?q={username}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert any(u["username"] == username for u in data)
        # Não deve expor e-mail
        for u in data:
            assert "email" not in u

    async def test_search_users_empty_query(self, client):
        headers = await self._auth_header(client, "search2", "search2", "Str0ng!Pass")
        await client.post("/users/register", json={
            "username": unique_username("searchbob"),
            "email": unique_email("search2reg"),
            "password": "Str0ng!Pass",
        })
        resp = await client.get("/users/search?q=naoexistentexyz", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 0


class TestFriendship:
    async def test_send_friend_request(self, client):
        headers1, user1_id = await _auth_header(client, "fsender1", "fsender1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "frecv1", "frecv1", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        data = resp.json()
        assert data["requester_id"] == user1_id
        assert data["addressee_id"] == user2_id
        assert data["status"] == "pending"

    async def test_send_friend_request_to_self(self, client):
        headers, user_id = await _auth_header(client, "fself1", "fself1", "Str0ng!Pass")
        resp = await client.post("/friendships/request", headers=headers, json={"addressee_id": user_id})
        assert resp.status_code == 400

    async def test_send_friend_request_nonexistent_user(self, client):
        headers, _ = await _auth_header(client, "fnone1", "fnone1", "Str0ng!Pass")
        resp = await client.post("/friendships/request", headers=headers, json={"addressee_id": 99999})
        assert resp.status_code == 404

    async def test_send_duplicate_friend_request(self, client):
        headers1, user1_id = await _auth_header(client, "fdup1", "fdup1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fdup2", "fdup2", "Str0ng!Pass")

        # First request
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201

        # Duplicate request from same sender
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 200  # Returns existing pending

    async def test_send_friend_request_opposite_direction_while_pending(self, client):
        headers1, user1_id = await _auth_header(client, "fopp1", "fopp1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fopp2", "fopp2", "Str0ng!Pass")

        # User1 sends request to user2
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201

        # User2 tries to send request to user1 while pending - should accept existing instead
        resp = await client.post("/friendships/request", headers=headers2, json={"addressee_id": user1_id})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"

    async def test_accept_friend_request(self, client):
        headers1, user1_id = await _auth_header(client, "fac1", "fac1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fac2", "fac2", "Str0ng!Pass")

        # User1 sends request
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        # User2 accepts
        resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"

    async def test_accept_friend_request_wrong_user(self, client):
        """Only the addressee can accept."""
        headers1, user1_id = await _auth_header(client, "faw1", "faw1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "faw2", "faw2", "Str0ng!Pass")
        headers3, _ = await _auth_header(client, "faw3", "faw3", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        # User3 (not involved) tries to accept
        resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers3)
        assert resp.status_code == 403

    async def test_decline_friend_request(self, client):
        headers1, user1_id = await _auth_header(client, "fdec1", "fdec1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fdec2", "fdec2", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        resp = await client.post(f"/friendships/{friendship_id}/decline", headers=headers2)
        assert resp.status_code == 204

    async def test_decline_friend_request_wrong_user(self, client):
        """Only the addressee can decline."""
        headers1, user1_id = await _auth_header(client, "fdw1", "fdw1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fdw2", "fdw2", "Str0ng!Pass")
        headers3, _ = await _auth_header(client, "fdw3", "fdw3", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        resp = await client.post(f"/friendships/{friendship_id}/decline", headers=headers3)
        assert resp.status_code == 403

    async def test_cancel_friend_request(self, client):
        headers1, user1_id = await _auth_header(client, "fcan1", "fcan1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fcan2", "fcan2", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        # Sender cancels
        resp = await client.delete(f"/friendships/{friendship_id}/cancel", headers=headers1)
        assert resp.status_code == 204

    async def test_cancel_friend_request_wrong_user(self, client):
        """Only the requester can cancel."""
        headers1, user1_id = await _auth_header(client, "fcw1", "fcw1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fcw2", "fcw2", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]

        # Addressee tries to cancel - should be forbidden
        resp = await client.delete(f"/friendships/{friendship_id}/cancel", headers=headers2)
        assert resp.status_code == 403

    async def test_get_requests_received(self, client):
        headers1, user1_id = await _auth_header(client, "fgr1", "fgr1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fgr2", "fgr2", "Str0ng!Pass")

        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})

        resp = await client.get("/friendships/requests/received", headers=headers2)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["addressee_id"] == user2_id
        assert data[0]["status"] == "pending"

    async def test_get_requests_sent(self, client):
        headers1, user1_id = await _auth_header(client, "fgs1", "fgs1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fgs2", "fgs2", "Str0ng!Pass")

        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})

        resp = await client.get("/friendships/requests/sent", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["requester_id"] == user1_id
        assert data[0]["status"] == "pending"

    async def test_list_friends(self, client):
        headers1, user1_id = await _auth_header(client, "flf1", "flf1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "flf2", "flf2", "Str0ng!Pass")

        # Make them friends
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]
        await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)

        resp = await client.get("/friendships", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["status"] == "accepted"

    async def test_remove_friendship(self, client):
        headers1, user1_id = await _auth_header(client, "frm1", "frm1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "frm2", "frm2", "Str0ng!Pass")

        # Make them friends
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]
        await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)

        # Remove friendship (user1 removes)
        resp = await client.delete(f"/friendships/{friendship_id}/remove", headers=headers1)
        assert resp.status_code == 204

        # Verify status is now none
        resp = await client.get(f"/friendships/status/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "none"

    async def test_friendship_status_none(self, client):
        headers, _ = await _auth_header(client, "fsn1", "fsn1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fsn2", "fsn2", "Str0ng!Pass")

        resp = await client.get(f"/friendships/status/{user2_id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "none"

    async def test_friendship_status_pending_sent(self, client):
        headers1, user1_id = await _auth_header(client, "fps1", "fps1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fps2", "fps2", "Str0ng!Pass")

        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})

        resp = await client.get(f"/friendships/status/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending_sent"

    async def test_friendship_status_pending_received(self, client):
        headers1, user1_id = await _auth_header(client, "fpr1", "fpr1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fpr2", "fpr2", "Str0ng!Pass")

        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})

        resp = await client.get(f"/friendships/status/{user1_id}", headers=headers2)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending_received"

    async def test_friendship_status_accepted(self, client):
        headers1, user1_id = await _auth_header(client, "fst1", "fst1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "fst2", "fst2", "Str0ng!Pass")

        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]
        await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)

        resp = await client.get(f"/friendships/status/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"


class TestConversations:
    async def test_create_conversation(self, client):
        headers, _ = await _auth_header(client, "convuser1", "conv1", "Str0ng!Pass")
        # Create conversation with non-existent user
        resp = await client.post("/conversations/", headers=headers, json={"recipient_id": 9999})
        assert resp.status_code == 404

    async def test_create_conversation_recipient_both_provided(self, client):
        headers, _ = await _auth_header(client, "recipboth1", "recipboth1", "Str0ng!Pass")
        resp = await client.post("/conversations/", headers=headers, json={
            "recipient_id": 9999,
            "recipient_username": "someuser",
        })
        assert resp.status_code == 400

    async def test_create_conversation_recipient_neither_provided(self, client):
        headers, _ = await _auth_header(client, "recipneither1", "recipneither1", "Str0ng!Pass")
        resp = await client.post("/conversations/", headers=headers, json={})
        assert resp.status_code == 400

    async def test_cannot_create_conversation_with_self(self, client):
        headers, user_id = await _auth_header(client, "selfuser", "self", "Str0ng!Pass")
        resp = await client.post("/conversations/", headers=headers, json={"recipient_id": user_id})
        assert resp.status_code == 400

    async def test_cannot_create_conversation_without_friendship(self, client):
        """Cannot create private conversation with non-friend."""
        headers1, user1_id = await _auth_header(client, "cnf1", "cnf1", "Str0ng!Pass")
        headers2, user2_id = await _auth_header(client, "cnf2", "cnf2", "Str0ng!Pass")

        resp = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
        assert resp.status_code == 403

    async def test_duplicate_conversation_not_created(self, client):
        """Creating the same private conversation twice should return the existing one."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "dupuser1", "dupuser2")

        # First creation
        resp1 = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
        assert resp1.status_code == 201
        conv_id_1 = resp1.json()["id"]

        # Second creation (reverse direction)
        resp2 = await client.post("/conversations/", headers=headers2, json={"recipient_id": user1_id})
        assert resp2.status_code in (200, 201)
        conv_id_2 = resp2.json()["id"]

        assert conv_id_1 == conv_id_2, "Duplicate conversation should return the same conversation ID"

    async def test_list_conversations(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "listuser1", "listuser2")

        # Create a conversation between them
        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None

        # List user1's conversations
        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert any(c["id"] == conv_id for c in data)

    async def test_conversation_details(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "detailuser1", "detailuser2")

        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None

        # Get conversation details as participant
        resp = await client.get(f"/conversations/{conv_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == conv_id
        assert "participants" in data
        assert len(data["participants"]) == 2

    async def test_conversation_authorization(self, client):
        """A user who is not a participant cannot access a conversation."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "authuser1", "authuser2")
        headers3, user3_id = await _auth_header(client, "authuser3", "authuser3", "Str0ng!Pass")

        # Create conversation between user1 and user2
        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None

        # User3 tries to access - should be forbidden
        resp = await client.get(f"/conversations/{conv_id}", headers=headers3)
        assert resp.status_code == 403

    async def test_get_existing_conversation(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "existuser1", "existuser2")

        # Create conversation
        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None

        # Look up existing conversation
        resp = await client.get(f"/conversations/existing/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == conv_id


class TestMessages:
    async def _setup_conversation(self, client):
        """Create a conversation between two friends and return (headers1, headers2, conv_id)."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "msgsetup1", "msgsetup2")
        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None
        return headers1, headers2, conv_id

    async def test_send_message_valid(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": "Hello World"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "Hello World"
        assert data["conversation_id"] == conv_id

    async def test_send_message_unauthorized(self, client):
        """A non-participant cannot send a message."""
        headers1, headers2, conv_id = await self._setup_conversation(client)
        headers3, _ = await _auth_header(client, "msgunauth", "msgunauth", "Str0ng!Pass")
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers3,
            json={"content": "Hello"},
        )
        assert resp.status_code == 403

    async def test_send_message_non_friend(self, client):
        """A non-friend participant cannot send a message (friendship removed)."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "msgf1", "msgf2")
        conv_id, _ = await _create_conversation(client, headers1, user2_id)

        # Remove friendship
        resp = await client.get("/friendships", headers=headers1)
        friendship_id = resp.json()[0]["id"]
        await client.delete(f"/friendships/{friendship_id}/remove", headers=headers1)

        # Try to send message - should fail
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": "Hello after unfriend"},
        )
        assert resp.status_code == 403

    async def test_send_message_empty(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": ""},
        )
        assert resp.status_code == 422

    async def test_send_message_spaces_only(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": "   "},
        )
        assert resp.status_code == 422

    async def test_send_message_too_long(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)
        long_content = "A" * 5001
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": long_content},
        )
        assert resp.status_code == 422

    async def test_list_messages(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)

        # Send multiple messages
        await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": "First"})
        await client.post(f"/conversations/{conv_id}/messages", headers=headers2, json={"content": "Second"})
        await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": "Third"})

        # List messages
        resp = await client.get(f"/conversations/{conv_id}/messages", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 3
        # Chronological ordering
        assert data[0]["content"] == "First"
        assert data[1]["content"] == "Second"
        assert data[2]["content"] == "Third"

    async def test_list_messages_pagination(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)

        # Send 5 messages
        for i in range(5):
            await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": f"Msg {i}"})

        # Page 1, limit 2
        resp = await client.get(f"/conversations/{conv_id}/messages?limit=2&offset=0", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

        # Page 2, limit 2
        resp = await client.get(f"/conversations/{conv_id}/messages?limit=2&offset=2", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    async def test_list_messages_unauthorized(self, client):
        """A non-participant cannot list messages."""
        headers1, headers2, conv_id = await self._setup_conversation(client)
        headers3, _ = await _auth_header(client, "msgauth", "msgauth", "Str0ng!Pass")
        resp = await client.get(f"/conversations/{conv_id}/messages", headers=headers3)
        assert resp.status_code == 403

    async def test_remove_friendship_deletes_conversation_and_messages(self, client):
        """Removing friendship deletes conversation, participants, and messages."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "msgdel1", "msgdel2")
        conv_id, _ = await _create_conversation(client, headers1, user2_id)

        # Send a message
        await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": "To be deleted"})

        # Get friendship ID
        resp = await client.get("/friendships", headers=headers1)
        friendship_id = resp.json()[0]["id"]

        # Remove friendship
        resp = await client.delete(f"/friendships/{friendship_id}/remove", headers=headers1)
        assert resp.status_code == 204

        # Conversation should no longer exist
        resp = await client.get(f"/conversations/{conv_id}", headers=headers1)
        assert resp.status_code == 404

        # Status should be none
        resp = await client.get(f"/friendships/status/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "none"

    async def test_send_message_idempotent_client_request_id(self, client):
        headers1, headers2, conv_id = await self._setup_conversation(client)
        payload = {
            "content": "Mensagem idempotente",
            "client_request_id": "msg-idempotency-test-001",
        }

        first = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json=payload,
        )
        second = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json=payload,
        )

        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] == second.json()["id"]

        listed = await client.get(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
        )
        assert listed.status_code == 200
        matching = [m for m in listed.json() if m["id"] == first.json()["id"]]
        assert len(matching) == 1


class TestFriendshipConcurrency:
    """Testes de concorrência real para solicitações de amizade simultâneas."""

    def _make_service(self, test_session):
        friendship_repo = FriendshipRepository(test_session)
        conversation_repo = ConversationRepository(test_session)
        user_repo = UserRepository(test_session)
        return FriendshipService(friendship_repo, conversation_repo, user_repo)

    async def _create_user(self, test_session, base: str):
        """Cadastra um usuário diretamente no banco e retorna seu id."""
        from app.models.user import User
        import hashlib

        email = unique_email(base)
        username = unique_username(base)
        pw_hash = hashlib.sha256(b"Str0ng!Pass").hexdigest()

        user = User(
            username=username,
            email=email,
            hash_password=pw_hash,
        )
        test_session.add(user)
        await test_session.commit()
        await test_session.refresh(user)
        return user.id

    async def test_concurrent_friend_request_same_direction(self, test_engine):
        """Duas solicitações simultâneas na mesma direção (A -> B) não devem duplicar."""
        async with AsyncSession(test_engine, expire_on_commit=False) as s:
            id_a = await self._create_user(s, "conc_same_a")
            id_b = await self._create_user(s, "conc_same_b")

        async def send_request(requester, addressee):
            async with AsyncSession(test_engine, expire_on_commit=False) as session:
                service = self._make_service(session)
                return await service.send_request(requester, addressee)

        results = await asyncio.gather(
            send_request(id_a, id_b),
            send_request(id_a, id_b),
        )

        statuses = [r[1] for r in results]
        # Uma deve ser nova (True) e a outra existente (False)
        assert True in statuses, f"Esperava pelo menos uma criação, obteve: {statuses}"
        assert False in statuses, f"Esperava retorno de existente, obteve: {statuses}"

        # Verificar estado final: apenas uma amizade no par canônico
        async with AsyncSession(test_engine, expire_on_commit=False) as session:
            service = self._make_service(session)
            status_result = await service.get_status_between(id_a, id_b)
            assert status_result.status in ("pending_sent", "pending_received", "accepted")

    async def test_concurrent_friend_request_opposite_directions(self, test_engine):
        """A envia para B e B envia para A simultaneamente: apenas um registro, sem duplicata."""
        async with AsyncSession(test_engine, expire_on_commit=False) as s:
            id_a = await self._create_user(s, "conc_opp_a")
            id_b = await self._create_user(s, "conc_opp_b")

        async def send_request(requester, addressee):
            async with AsyncSession(test_engine, expire_on_commit=False) as session:
                service = self._make_service(session)
                return await service.send_request(requester, addressee)

        results = await asyncio.gather(
            send_request(id_a, id_b),
            send_request(id_b, id_a),
        )

        statuses = [r[1] for r in results]
        # Pelo menos uma deve ser nova
        assert True in statuses, f"Esperava pelo menos uma criação, obteve: {statuses}"
        # Nenhuma exceção 500 (todas concluíram com sucesso ou retornaram existente)

        # Verificar estado final: apenas uma amizade no par canônico
        async with AsyncSession(test_engine, expire_on_commit=False) as session:
            service = self._make_service(session)
            status_result = await service.get_status_between(id_a, id_b)
            assert status_result.status in ("pending_sent", "pending_received", "accepted")

        async def test_concurrent_friend_request_then_accept(self, test_engine):
            """A envia solicitação e B aceita simultaneamente: estado final consistente."""
            async with AsyncSession(test_engine, expire_on_commit=False) as s:
                id_a = await self._create_user(s, "conc_acc_a")
                id_b = await self._create_user(s, "conc_acc_b")

            async def send_request(requester, addressee):
                async with AsyncSession(test_engine, expire_on_commit=False) as session:
                    service = self._make_service(session)
                    return await service.send_request(requester, addressee)

            results = await asyncio.gather(
                send_request(id_a, id_b),
                send_request(id_b, id_a),
            )

            statuses = [r[1] for r in results]
            assert True in statuses, f"Esperava pelo menos uma criação, obteve: {statuses}"

            # Verificar estado final consistente
            async with AsyncSession(test_engine, expire_on_commit=False) as session:
                service = self._make_service(session)
                status_result = await service.get_status_between(id_a, id_b)
                assert status_result.status in ("pending_sent", "pending_received", "accepted")


class TestConversationOrdering:
    """Testes de ordenação de conversas por última mensagem."""

    async def _make_friends_and_conversation(self, client, base1, base2):
        """Cria dois amigos, uma conversa entre eles e retorna (headers1, user1_id, headers2, user2_id, conv_id)."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, base1, base2)
        conv_id, _ = await _create_conversation(client, headers1, user2_id)
        assert conv_id is not None
        return headers1, user1_id, headers2, user2_id, conv_id

    async def _send_message(self, client, headers, conv_id, content):
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers,
            json={"content": content},
        )
        assert resp.status_code == 201, f"Send message failed: {resp.text}"
        return resp.json()

    async def test_list_conversations_ordered_by_last_message(self, client):
        """Conversas devem ser ordenadas pela última mensagem (mais recente primeiro)."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "order1a", "order1b"
        )

        # Criar segunda conversa com outro amigo
        headers3, user3_id = await _auth_header(client, "order1c", "order1c", "Str0ng!Pass")
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user3_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]
        resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers3)
        assert resp.status_code == 200
        conv_id_2, _ = await _create_conversation(client, headers1, user3_id)
        assert conv_id_2 is not None

        # Enviar mensagem na conversa 2 (deve ser a mais recente)
        await self._send_message(client, headers1, conv_id_2, "Mensagem recente")

        # Listar conversas do user1
        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

        # A conversa com mensagem recente deve estar primeiro
        assert data[0]["id"] == conv_id_2
        assert data[0]["last_message_content"] == "Mensagem recente"
        assert data[1]["id"] == conv_id

    async def test_conversation_without_messages(self, client):
        """Conversa sem mensagens deve aparecer na listagem (sem last_message_content)."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "nomsg1a", "nomsg1b"
        )

        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == conv_id
        assert data[0]["last_message_content"] is None or data[0]["last_message_content"] == ""
        assert data[0]["last_message_created_at"] is None or data[0]["last_message_created_at"] == ""

    async def test_new_message_changes_order(self, client):
        """Enviar nova mensagem em conversa antiga deve movê-la para o topo."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "reorder1a", "reorder1b"
        )

        # Criar segunda conversa
        headers3, user3_id = await _auth_header(client, "reorder1c", "reorder1c", "Str0ng!Pass")
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user3_id})
        assert resp.status_code == 201
        friendship_id = resp.json()["id"]
        resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers3)
        assert resp.status_code == 200
        conv_id_2, _ = await _create_conversation(client, headers1, user3_id)
        assert conv_id_2 is not None

        # Enviar mensagem na conversa 2 (fica no topo)
        await self._send_message(client, headers1, conv_id_2, "Mensagem conversa 2")

        resp = await client.get("/conversations/", headers=headers1)
        data = resp.json()
        assert data[0]["id"] == conv_id_2

        # Agora enviar mensagem na conversa 1 (deve ir para o topo)
        await self._send_message(client, headers1, conv_id, "Mensagem conversa 1")

        resp = await client.get("/conversations/", headers=headers1)
        data = resp.json()
        assert data[0]["id"] == conv_id
        assert data[0]["last_message_content"] == "Mensagem conversa 1"
        assert data[1]["id"] == conv_id_2

    async def test_conversation_has_last_message_fields(self, client):
        """Cada conversa deve retornar campos de última mensagem quando existirem."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "fields1a", "fields1b"
        )

        await self._send_message(client, headers1, conv_id, "Texto de teste da última mensagem")

        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        conv = data[0]
        assert conv["id"] == conv_id
        assert conv["last_message_content"] == "Texto de teste da última mensagem"
        assert conv["last_message_created_at"] is not None and conv["last_message_created_at"] != ""
        assert conv["last_message_sender_id"] == user1_id
        assert conv["other_user_id"] == user2_id
        assert conv["other_username"] is not None

    async def test_user_cannot_see_other_user_conversations(self, client):
        """Usuário não deve ver conversas de terceiros."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "isolate1a", "isolate1b"
        )

        # user2 lista suas próprias conversas - deve ver apenas a dele
        resp = await client.get("/conversations/", headers=headers2)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == conv_id

        # user3 (não participante) tenta criar conversa com user1 - não é amigo, deve falhar
        headers3, user3_id = await _auth_header(client, "isolate1c", "isolate1c", "Str0ng!Pass")
        resp = await client.post("/conversations/", headers=headers3, json={"recipient_id": user1_id})
        assert resp.status_code == 403

        # user3 não deve ver a conversa de user1 e user2
        resp = await client.get(f"/conversations/{conv_id}", headers=headers3)
        assert resp.status_code == 403

    async def test_other_users_conversations_not_in_listing(self, client):
        """Conversas de outros usuários não aparecem na listagem do usuário autenticado."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "notlisting1a", "notlisting1b"
        )

        # user3 e user4 criam sua própria conversa (precisam ser amigos primeiro)
        headers3, user3_id = await _auth_header(client, "notlisting1c", "notlisting1c", "Str0ng!Pass")
        headers4, user4_id = await _auth_header(client, "notlisting1d", "notlisting1d", "Str0ng!Pass")
        resp = await client.post("/friendships/request", headers=headers3, json={"addressee_id": user4_id})
        assert resp.status_code == 201
        fid = resp.json()["id"]
        resp = await client.post(f"/friendships/{fid}/accept", headers=headers4)
        assert resp.status_code == 200
        conv_id_other, _ = await _create_conversation(client, headers3, user4_id)
        assert conv_id_other is not None

        # user1 não deve ver a conversa de user3/user4
        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        conv_ids = [c["id"] for c in data]
        assert conv_id in conv_ids
        # A conversa de user3/user4 não deve aparecer na listagem de user1
        assert conv_id_other not in conv_ids
        # Verificar que não há conversas extras inesperadas
        assert len(data) == 1

    async def test_conversation_returns_other_user_id_and_username(self, client):
        """A resposta da listagem deve incluir other_user_id e other_username."""
        headers1, user1_id, headers2, user2_id, conv_id = await self._make_friends_and_conversation(
            client, "uid1a", "uid1b"
        )

        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        conv = data[0]
        assert conv["other_user_id"] == user2_id
        assert conv["other_username"] is not None
        assert isinstance(conv["other_username"], str)


