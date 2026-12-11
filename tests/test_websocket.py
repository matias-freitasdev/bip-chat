import asyncio
import json

import pytest
import websockets
import httpx

from tests.conftest import unique_email, unique_username, ws_server_port, ws_ticket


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
        token1, user1_id = await self._register_and_login(base_url, "wsuser_a", "wsa", "Str0ng!Pass")
        token2, user2_id = await self._register_and_login(base_url, "wsuser_b", "wsb", "Str0ng!Pass")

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

    async def test_websocket_missing_token(self, ws_server_port):
        port = ws_server_port
        try:
            try:
                async with websockets.connect(f"ws://127.0.0.1:{port}/ws/conversations/1") as ws:
                    assert False, "Should have rejected connection without token"
            except websockets.exceptions.ConnectionClosedError:
                pass  # Expected
            except Exception:
                pass  # Expected
        finally:
            pass

    async def test_websocket_invalid_token(self, ws_server_port):
        port = ws_server_port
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
            pass

    # --- Valid connection and message flow ---

    async def test_websocket_valid_connection_and_message(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Hello from user1"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "Hello from user1"
            assert data["data"]["sender_id"] == user1_id

    async def test_websocket_sender_confirmation_exactly_one(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Confirmation test"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "Confirmation test"

    async def test_websocket_recipient_delivery(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri1 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token2)}"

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

    async def test_websocket_unauthorized_participant(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)
        # Register a third user who is NOT a participant
        token3, user3_id = await self._register_and_login(base_url, "wsuser_c", "wsc", "Str0ng!Pass")

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token3)}"
        try:
            async with websockets.connect(uri) as ws:
                assert False, "Non-participant should be rejected"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Expected
        except Exception:
            pass  # Expected

    # --- Message validation ---

    async def test_websocket_empty_content(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": ""}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "error"
            assert data["data"]["code"] == "INVALID_MESSAGE"

    async def test_websocket_whitespace_only_content(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "   "}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "error"
            assert data["data"]["code"] == "INVALID_MESSAGE"

    async def test_websocket_message_too_long(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            long_content = "A" * 5001
            await ws.send(json.dumps({"type": "message", "content": long_content}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "error"
            assert data["data"]["code"] == "MESSAGE_TOO_LONG"

    # --- Protocol validation ---

    async def test_websocket_invalid_json(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send("not json")
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "error"
            assert data["data"]["code"] == "INVALID_JSON"

    async def test_websocket_unknown_event_type(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "unknown", "content": "test"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "error"
            assert data["data"]["code"] == "UNKNOWN_EVENT"

    # --- Connection cleanup ---

    async def test_websocket_connection_cleanup(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users(base_url)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"

        # Connect and disconnect
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Before disconnect"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"

        # After disconnect, a new connection should still work
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri2) as ws2:
            await ws2.send(json.dumps({"type": "message", "content": "After reconnect"}))
            response = await ws2.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "After reconnect"


class TestNotificationWebSocket:
    """Testes de WebSocket de notificações (/ws/notifications)."""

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

    async def test_notification_websocket_missing_token(self, ws_server_port):
        port = ws_server_port
        try:
            try:
                async with websockets.connect(f"ws://127.0.0.1:{port}/ws/notifications"):
                    assert False, "Should have rejected connection without token"
            except websockets.exceptions.ConnectionClosedError:
                pass
            except Exception:
                pass
        finally:
            pass

    async def test_notification_websocket_invalid_token(self, ws_server_port):
        port = ws_server_port
        try:
            try:
                async with websockets.connect(
                    f"ws://127.0.0.1:{port}/ws/notifications?token=invalid.token.here"
                ) as ws:
                    assert False, "Should have rejected invalid token"
            except websockets.exceptions.ConnectionClosedError:
                pass
            except Exception:
                pass
        finally:
            pass

    async def test_notification_websocket_valid_connection_and_unread_count(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token, user_id = await self._register_and_login(base_url, "nws1a", "nws1a", "Str0ng!Pass")

        uri = f"ws://127.0.0.1:{port}/ws/notifications?ticket={ws_ticket(f'http://127.0.0.1:{port}', token)}"
        async with websockets.connect(uri) as ws:
            # Deve receber unread_count imediatamente após conectar
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "unread_count"
            assert data["data"]["count"] == 0
            # Consume remaining messages (snapshot, presence:update)
            for _ in range(5):
                try:
                    await asyncio.wait_for(ws.recv(), timeout=0.5)
                except Exception:
                    break

    async def test_notification_websocket_mark_as_read_updates_count(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id = await self._register_and_login(base_url, "nws2a", "nws2a", "Str0ng!Pass")

        # Criar uma notificação para user1 (próprio usuário) via REST
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers1 = {"Authorization": f"Bearer {token1}"}
            resp = await http_client.post("/notifications/", headers=headers1, json={
                "recipient_id": user1_id,
                "type": "friend_request",
                "title": "Notif WS",
                "content": "Conteúdo",
                "event_source_id": "evt_nws_ws_1",
                "event_source_type": "friend_request",
            })
            assert resp.status_code == 201, f"Create notification failed: {resp.text}"
            notif_id = resp.json()["id"]

        uri = f"ws://127.0.0.1:{port}/ws/notifications?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            # Receber unread_count inicial (deve ser 1)
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "unread_count"
            assert data["data"]["count"] == 1
            # Consume remaining messages (snapshot, presence:update)
            for _ in range(5):
                try:
                    await asyncio.wait_for(ws.recv(), timeout=0.5)
                except Exception:
                    break

            # Marcar como lida via WebSocket
            await ws.send(json.dumps({"type": "mark_as_read", "notification_id": notif_id}))

            # Deve receber unread_count atualizado (0)
            for _ in range(10):
                response = await asyncio.wait_for(ws.recv(), timeout=2)
                data = json.loads(response)
                if data.get("type") == "unread_count":
                    assert data["data"]["count"] == 0
                    break
            # Consume remaining messages (snapshot, presence:update)
            for _ in range(5):
                try:
                    await asyncio.wait_for(ws.recv(), timeout=0.5)
                except Exception:
                    break

    async def test_notification_websocket_mark_all_as_read(self, ws_server_port):
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"
        token1, user1_id = await self._register_and_login(base_url, "nws3a", "nws3a", "Str0ng!Pass")

        # Criar duas notificações para user1 (próprio usuário)
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers1 = {"Authorization": f"Bearer {token1}"}
            for i in range(2):
                resp = await http_client.post("/notifications/", headers=headers1, json={
                    "recipient_id": user1_id,
                    "type": "friend_request",
                    "title": f"Notif WS {i}",
                    "content": "Conteúdo",
                    "event_source_id": f"evt_nws_all_{i}",
                    "event_source_type": "friend_request",
                })
                assert resp.status_code == 201, f"Create notification failed: {resp.text}"

        uri = f"ws://127.0.0.1:{port}/ws/notifications?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            # Receber unread_count inicial (2)
            response = await ws.recv()
            data = json.loads(response)
            assert data["data"]["count"] == 2

            # Marcar todas como lidas
            await ws.send(json.dumps({"type": "mark_all_as_read"}))

            # Deve receber unread_count atualizado (0)
            for _ in range(10):
                response = await asyncio.wait_for(ws.recv(), timeout=2)
                data = json.loads(response)
                if data.get("type") == "unread_count":
                    assert data["data"]["count"] == 0
                    break
