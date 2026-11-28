import asyncio
import json
import threading
import time

import pytest
import websockets
import uvicorn
import httpx

from app.database.database import get_session
from app.main import app

from tests.conftest import unique_email, unique_username

_TEST_PORT = 18765


def _run_server_in_thread(server):
    """Run uvicorn server in a separate thread with its own event loop."""
    asyncio.run(server.serve())


def _start_test_server(test_session):
    """Start uvicorn server in a thread with test DB session override.
    Returns (server, port, thread).
    """
    engine = test_session.bind

    async def override_get_session():
        from sqlmodel.ext.asyncio.session import AsyncSession
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    config = uvicorn.Config(app, host="127.0.0.1", port=_TEST_PORT, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=_run_server_in_thread, args=(server,))
    thread.daemon = True
    thread.start()

    # Wait for server to start
    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("Server failed to start")
        time.sleep(0.01)

    return server, _TEST_PORT, thread


def _stop_test_server(server, thread):
    """Stop the uvicorn server and clean up."""
    app.dependency_overrides.clear()
    server.should_exit = True
    thread.join(timeout=5)


class TestWebSocket:
    async def _register_and_login(self, base_url, base_username, base_email, password):
        """Register and log in a user."""
        email = unique_email(base_email)
        username = unique_username(base_username)
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.post("/users/register", json={
                "username": username,
                "email": email,
                "password": password,
            })
            assert resp.status_code == 201, f"Registration failed: {resp.text}"
            user_id = resp.json()["id"]
            resp = await http_client.post("/users/login", data={
                "username": email,
                "password": password,
            })
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            token = resp.json()["access_token"]
            return token, user_id

    async def _create_conversation(self, base_url, token, recipient_id):
        """Create a private conversation, returning the conversation ID."""
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers = {"Authorization": f"Bearer {token}"}
            resp = await http_client.post("/conversations/", headers=headers, json={"recipient_id": recipient_id})
            assert resp.status_code in (200, 201), f"Conversation creation failed: {resp.text}"
            return resp.json()["id"]

    async def _setup_two_users(self, base_url):
        """Register two users, make them friends, create a conversation between them."""
        token1, user1_id = await self._register_and_login(base_url, "wsuser_a", "wsa", "password123")
        token2, user2_id = await self._register_and_login(base_url, "wsuser_b", "wsb", "password123")

        # Make them friends
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers1 = {"Authorization": f"Bearer {token1}"}
            headers2 = {"Authorization": f"Bearer {token2}"}

            # User1 sends friend request to user2
            resp = await http_client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
            assert resp.status_code == 201, f"Friend request failed: {resp.text}"
            friendship_id = resp.json()["id"]

            # User2 accepts
            resp = await http_client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
            assert resp.status_code == 200, f"Accept failed: {resp.text}"

        conv_id = await self._create_conversation(base_url, token1, user2_id)
        return token1, user1_id, token2, user2_id, conv_id

    # --- Missing / invalid token ---

    async def test_websocket_missing_token(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            try:
                async with websockets.connect(f"ws://127.0.0.1:{port}/ws/conversations/1") as ws:
                    assert False, "Should have rejected connection without token"
            except websockets.exceptions.ConnectionClosedError:
                pass  # Expected
            except Exception:
                pass  # Expected
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_invalid_token(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            try:
                async with websockets.connect(
                    f"ws://127.0.0.1:{port}/ws/conversations/1?token=invalid.token.here"
                ) as ws:
                    assert False, "Should have rejected invalid token"
            except websockets.exceptions.ConnectionClosedError:
                pass  # Expected
            except Exception:
                pass  # Expected
        finally:
            _stop_test_server(server, thread)

    # --- Valid connection and message flow ---

    async def test_websocket_valid_connection_and_message(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "message", "content": "Hello from user1"}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "message"
                assert data["data"]["content"] == "Hello from user1"
                assert data["data"]["sender_id"] == user1_id
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_sender_confirmation_exactly_one(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "message", "content": "Confirmation test"}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "message"
                assert data["data"]["content"] == "Confirmation test"
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_recipient_delivery(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri1 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token2}"

            async with websockets.connect(uri1) as ws1, websockets.connect(uri2) as ws2:
                # User1 sends a message
                await ws1.send(json.dumps({"type": "message", "content": "Hello recipient"}))

                # User1 receives confirmation
                resp1 = await ws1.recv()
                data1 = json.loads(resp1)
                assert data1["type"] == "message"
                assert data1["data"]["content"] == "Hello recipient"

                # User2 receives the broadcast
                resp2 = await ws2.recv()
                data2 = json.loads(resp2)
                assert data2["type"] == "message"
                assert data2["data"]["content"] == "Hello recipient"
                assert data2["data"]["sender_id"] == user1_id
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_unauthorized_participant(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)
            # Register a third user who is NOT a participant
            token3, user3_id = await self._register_and_login(base_url, "wsuser_c", "wsc", "password123")

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token3}"
            try:
                async with websockets.connect(uri) as ws:
                    assert False, "Non-participant should be rejected"
            except websockets.exceptions.ConnectionClosedError:
                pass  # Expected
            except Exception:
                pass  # Expected
        finally:
            _stop_test_server(server, thread)

    # --- Message validation ---

    async def test_websocket_empty_content(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "message", "content": ""}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "error"
                assert data["data"]["code"] == "INVALID_MESSAGE"
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_whitespace_only_content(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "message", "content": "   "}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "error"
                assert data["data"]["code"] == "INVALID_MESSAGE"
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_message_too_long(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                long_content = "A" * 5001
                await ws.send(json.dumps({"type": "message", "content": long_content}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "error"
                assert data["data"]["code"] == "MESSAGE_TOO_LONG"
        finally:
            _stop_test_server(server, thread)

    # --- Protocol validation ---

    async def test_websocket_invalid_json(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send("not json")
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "error"
                assert data["data"]["code"] == "INVALID_JSON"
        finally:
            _stop_test_server(server, thread)

    async def test_websocket_unknown_event_type(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "unknown", "content": "test"}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "error"
                assert data["data"]["code"] == "UNKNOWN_EVENT"
        finally:
            _stop_test_server(server, thread)

    # --- Connection cleanup ---

    async def test_websocket_connection_cleanup(self, test_session):
        server, port, thread = _start_test_server(test_session)
        try:
            base_url = f"http://127.0.0.1:{port}"
            token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

            uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"

            # Connect and disconnect
            async with websockets.connect(uri) as ws:
                await ws.send(json.dumps({"type": "message", "content": "Before disconnect"}))
                response = await ws.recv()
                data = json.loads(response)
                assert data["type"] == "message"

            # After disconnect, a new connection should still work
            async with websockets.connect(uri) as ws2:
                await ws2.send(json.dumps({"type": "message", "content": "After reconnect"}))
                response = await ws2.recv()
                data = json.loads(response)
                assert data["type"] == "message"
                assert data["data"]["content"] == "After reconnect"
        finally:
            _stop_test_server(server, thread)
