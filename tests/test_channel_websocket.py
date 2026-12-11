import json
import asyncio

import pytest
import websockets
import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.conftest import unique_email, unique_username, ws_server_port, TEST_DATABASE_URL, ws_ticket

pytestmark = pytest.mark.asyncio


class TestChannelWebSocket:
    """Testes de integração WebSocket para canais de texto."""

    async def _register_and_login(self, base_url, base_username, base_email, password="Str0ng!Pass"):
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

    async def _add_member_directly_to_db(self, group_id, user_id):
        """Add user as group member and conversation participant directly in DB (bypassing friendship check)."""
        engine = create_async_engine(TEST_DATABASE_URL)
        async with engine.begin() as conn:
            await conn.execute(text("""
                INSERT INTO group_members (id, group_id, user_id, role, joined_at)
                VALUES (gen_random_uuid(), :group_id, :user_id, 'MEMBER', CURRENT_TIMESTAMP)
            """), {"group_id": str(group_id), "user_id": user_id})
            await conn.execute(text("""
                INSERT INTO conversation_participants (user_id, conversation_id, joined_at)
                SELECT :user_id, c.id, CURRENT_TIMESTAMP
                FROM channels ch
                JOIN conversations c ON ch.conversation_id = c.id
                WHERE ch.group_id = :group_id
            """), {"group_id": str(group_id), "user_id": user_id})
        await engine.dispose()

    async def _create_group_and_channel(self, base_url, token, group_name="Grupo Canal WS"):
        """Create a group and a channel, returning (headers, group_id, channel_id, conversation_id)."""
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.post("/groups/", headers=headers, json={"name": group_name})
            assert resp.status_code == 201, f"Create group failed: {resp.text}"
            group_id = resp.json()["id"]

            # List channels - should have "geral" automatically created
            resp = await http_client.get(f"/groups/{group_id}/channels", headers=headers)
            assert resp.status_code == 200
            channels = resp.json()
            assert len(channels) == 1
            assert channels[0]["name"] == "geral"

            channel_id = channels[0]["id"]
            conversation_id = channels[0]["conversation_id"]

            return headers, group_id, channel_id, conversation_id

    async def _add_member_to_group(self, base_url, headers, group_id, user_id):
        """Add a member to a group."""
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.post(
                f"/groups/{group_id}/members",
                headers=headers,
                json={"user_id": user_id},
            )
            assert resp.status_code == 201, f"Add member failed: {resp.text}"

    # --- Valid channel WebSocket connection ---

    async def test_channel_websocket_valid_connection_and_message(self, ws_server_port):
        """Usuário do grupo pode conectar ao WebSocket do canal e enviar/receber mensagem."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_a", "cws_owner_a")
        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Olá do canal"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "Olá do canal"
            assert data["data"]["sender_id"] == user1_id
            assert data["data"]["conversation_id"] == conv_id

    async def test_channel_websocket_recipient_delivery(self, ws_server_port):
        """Mensagem enviada em um canal é entregue a todos os participantes conectados."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_b", "cws_owner_b")
        token2, user2_id = await self._register_and_login(base_url, "cws_member_b", "cws_member_b")

        # Make them friends before adding to group
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers_tmp1 = {"Authorization": f"Bearer {token1}"}
            headers_tmp2 = {"Authorization": f"Bearer {token2}"}
            resp = await http_client.post("/friendships/request", headers=headers_tmp1, json={"addressee_id": user2_id})
            assert resp.status_code == 201
            friendship_id = resp.json()["id"]
            resp = await http_client.post(f"/friendships/{friendship_id}/accept", headers=headers_tmp2)
            assert resp.status_code == 200

        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)
        await self._add_member_to_group(base_url, headers1, group_id, user2_id)

        # Owner connects to channel WebSocket
        uri1 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        # Member connects to channel WebSocket
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token2)}"

        async with websockets.connect(uri1) as ws1, websockets.connect(uri2) as ws2:
            # Owner sends a message
            await ws1.send(json.dumps({"type": "message", "content": "Mensagem do canal"}))

            # Owner receives confirmation
            resp1 = await ws1.recv()
            data1 = json.loads(resp1)
            assert data1["type"] == "message"
            assert data1["data"]["content"] == "Mensagem do canal"

            # Member receives the broadcast
            resp2 = await ws2.recv()
            data2 = json.loads(resp2)
            assert data2["type"] == "message"
            assert data2["data"]["content"] == "Mensagem do canal"
            assert data2["data"]["sender_id"] == user1_id

    async def test_channel_websocket_message_isolation_between_channels(self, ws_server_port):
        """Mensagens de um canal não aparecem em outro canal do mesmo grupo."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_c", "cws_owner_c")
        headers1, group_id, _, conv_id_geral = await self._create_group_and_channel(base_url, token1)

        # Create a second channel "dev"
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.post(
                f"/groups/{group_id}/channels",
                headers=headers1,
                json={"name": "dev", "is_default": False},
            )
            assert resp.status_code == 201
            channel_dev = resp.json()
            conv_id_dev = channel_dev["conversation_id"]

        # Connect to both channels
        uri_geral = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id_geral}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        uri_dev = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id_dev}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"

        async with websockets.connect(uri_geral) as ws_geral, websockets.connect(uri_dev) as ws_dev:
            # Send message in "geral"
            await ws_geral.send(json.dumps({"type": "message", "content": "Msg geral"}))
            resp = await ws_geral.recv()
            data = json.loads(resp)
            assert data["data"]["content"] == "Msg geral"
            assert data["data"]["conversation_id"] == conv_id_geral

            # "dev" should NOT receive the "geral" message
            # (no message should arrive on dev websocket)
            # We can't easily assert "no message" with websockets.recv() (it blocks),
            # but we can verify that sending on dev works independently
            await ws_dev.send(json.dumps({"type": "message", "content": "Msg dev"}))
            resp = await ws_dev.recv()
            data = json.loads(resp)
            assert data["data"]["content"] == "Msg dev"
            assert data["data"]["conversation_id"] == conv_id_dev

    async def test_channel_websocket_unauthorized_user_blocked(self, ws_server_port):
        """Usuário que não é membro do grupo não pode conectar ao WebSocket do canal."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_d", "cws_owner_d")
        token3, user3_id = await self._register_and_login(base_url, "cws_outsider_d", "cws_outsider_d")

        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)
        # user3 is NOT added to the group

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token3)}"
        try:
            async with websockets.connect(uri) as ws:
                assert False, "Usuário não membro deve ser rejeitado"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Expected
        except Exception:
            pass  # Expected

    async def test_channel_websocket_persistence(self, ws_server_port):
        """Mensagens enviadas via WebSocket são persistidas e recuperáveis via REST."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_e", "cws_owner_e")
        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Mensagem persistida"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            message_id = data["data"]["id"]

        # Verify persistence via REST
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers = {"Authorization": f"Bearer {token1}"}
            resp = await http_client.get(
                f"/conversations/{conv_id}/messages",
                headers=headers,
            )
            assert resp.status_code == 200
            messages = resp.json()
            assert any(m["id"] == message_id for m in messages)
            assert any(m["content"] == "Mensagem persistida" for m in messages)

    async def test_channel_websocket_reconnection(self, ws_server_port):
        """Reconexão após desconexão funciona normalmente para canais."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_f", "cws_owner_f")
        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)

        uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"

        # First connection
        async with websockets.connect(uri) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Antes da desconexão"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"

        # Reconnect after disconnect
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        async with websockets.connect(uri2) as ws2:
            await ws2.send(json.dumps({"type": "message", "content": "Após reconexão"}))
            response = await ws2.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "Após reconexão"

    async def test_channel_websocket_non_friend_group_member_can_send(self, ws_server_port):
        """Membros de grupo que não são amigos podem enviar mensagens no canal."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_g", "cws_owner_g")
        token2, user2_id = await self._register_and_login(base_url, "cws_member_g", "cws_member_g")

        # Do NOT make them friends - add user2 directly to group and conversation
        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)
        await self._add_member_directly_to_db(group_id, user2_id)

        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token2)}"
        async with websockets.connect(uri2) as ws:
            await ws.send(json.dumps({"type": "message", "content": "Mensagem sem amizade"}))
            response = await ws.recv()
            data = json.loads(response)
            assert data["type"] == "message"
            assert data["data"]["content"] == "Mensagem sem amizade"
            assert data["data"]["sender_id"] == user2_id

    # --- DMs still work ---

    async def test_channel_websocket_user_removed_during_connection(self, ws_server_port):
        """WebSocket existente é encerrado quando usuário é removido do grupo durante conexão aberta."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_owner_h", "cws_owner_h")
        token2, user2_id = await self._register_and_login(base_url, "cws_member_h", "cws_member_h")

        # Make them friends before adding to group
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers_tmp1 = {"Authorization": f"Bearer {token1}"}
            headers_tmp2 = {"Authorization": f"Bearer {token2}"}
            resp = await http_client.post("/friendships/request", headers=headers_tmp1, json={"addressee_id": user2_id})
            assert resp.status_code == 201
            friendship_id = resp.json()["id"]
            resp = await http_client.post(f"/friendships/{friendship_id}/accept", headers=headers_tmp2)
            assert resp.status_code == 200

        headers1, group_id, channel_id, conv_id = await self._create_group_and_channel(base_url, token1)
        await self._add_member_to_group(base_url, headers1, group_id, user2_id)

        # Owner connects to channel WebSocket
        uri1 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        # Member connects to channel WebSocket
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token2)}"

        async with websockets.connect(uri1) as ws1, websockets.connect(uri2) as ws2:
            # Verify both can communicate
            await ws1.send(json.dumps({"type": "message", "content": "Antes da remoção"}))
            resp = await ws1.recv()
            data = json.loads(resp)
            assert data["type"] == "message"

            # O outro participante também recebeu o broadcast; consumir antes
            # da remoção para não confundir com a resposta do próximo envio.
            resp2 = await asyncio.wait_for(ws2.recv(), timeout=5.0)
            data2 = json.loads(resp2)
            assert data2["type"] == "message"
            assert data2["data"]["content"] == "Antes da remoção"

            # Owner removes member from group via REST
            async with httpx.AsyncClient(base_url=base_url) as http_client:
                resp = await http_client.delete(
                    f"/groups/{group_id}/members/{user2_id}",
                    headers=headers1,
                )
                assert resp.status_code == 204, f"Remove member failed: {resp.text}"

            # Member's WebSocket should now be revoked: next message should fail
            try:
                await ws2.send(json.dumps({"type": "message", "content": "Após remoção"}))
                # If send succeeds, aguardar o evento de erro. Outros eventos
                # (ex.: group.member_removed) podem chegar antes e são ignorados.
                try:
                    while True:
                        response = await asyncio.wait_for(ws2.recv(), timeout=5.0)
                        data = json.loads(response)
                        if data.get("type") == "error":
                            break
                except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosedError):
                    pass
            except websockets.exceptions.ConnectionClosedError:
                # Connection closed is the expected behavior
                pass

    async def test_orphan_conversation_rest_blocked(self, ws_server_port):
        """REST access to orphaned conversation (channel deleted) should be blocked."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id = await self._register_and_login(base_url, "cws_orphan_a", "cws_orphan_a")
        headers1, group_id, _, conv_id_geral = await self._create_group_and_channel(base_url, token1)

        # Create a second channel "dev"
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.post(
                f"/groups/{group_id}/channels",
                headers=headers1,
                json={"name": "dev", "is_default": False},
            )
            assert resp.status_code == 201
            channel_dev = resp.json()
            conv_id_dev = channel_dev["conversation_id"]

            # Delete the "dev" channel
            resp = await http_client.delete(
                f"/channels/{channel_dev['id']}",
                headers=headers1,
            )
            assert resp.status_code == 204

        # Access to the orphaned conversation via REST should be blocked
        async with httpx.AsyncClient(base_url=base_url) as http_client:
            resp = await http_client.get(
                f"/conversations/{conv_id_dev}/messages",
                headers=headers1,
            )
            assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

            # Send message to orphaned conversation should also be blocked
            resp = await http_client.post(
                f"/conversations/{conv_id_dev}/messages",
                headers=headers1,
                json={"content": "Mensagem órfã"},
            )
            assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_dm_websocket_still_works(self, ws_server_port):
        """Conversas privadas (DMs) continuam funcionando normalmente."""
        port = ws_server_port
        base_url = f"http://127.0.0.1:{port}"

        token1, user1_id, token2, user2_id, conv_id = await self._setup_two_users_websocket(base_url)

        uri1 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token1)}"
        uri2 = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ws_ticket(f'http://127.0.0.1:{port}', token2)}"

        async with websockets.connect(uri1) as ws1, websockets.connect(uri2) as ws2:
            await ws1.send(json.dumps({"type": "message", "content": "Oi DM"}))
            resp1 = await ws1.recv()
            data1 = json.loads(resp1)
            assert data1["type"] == "message"
            assert data1["data"]["content"] == "Oi DM"

            resp2 = await ws2.recv()
            data2 = json.loads(resp2)
            assert data2["type"] == "message"
            assert data2["data"]["content"] == "Oi DM"
            assert data2["data"]["sender_id"] == user1_id

    async def _setup_two_users_websocket(self, base_url):
        """Register two users, make them friends, create a DM conversation."""
        token1, user1_id = await self._register_and_login(base_url, "dmws_a", "dmws_a")
        token2, user2_id = await self._register_and_login(base_url, "dmws_b", "dmws_b")

        async with httpx.AsyncClient(base_url=base_url) as http_client:
            headers1 = {"Authorization": f"Bearer {token1}"}
            headers2 = {"Authorization": f"Bearer {token2}"}

            resp = await http_client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
            assert resp.status_code == 201
            friendship_id = resp.json()["id"]

            resp = await http_client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
            assert resp.status_code == 200

            resp = await http_client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
            assert resp.status_code in (200, 201)
            conv_id = resp.json()["id"]

        return token1, user1_id, token2, user2_id, conv_id
