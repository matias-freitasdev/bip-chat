"""Testes do heartbeat de aplicação e da estabilidade de presença dos WebSockets."""

import asyncio
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import websockets

from app.websocket.presence import ConnectionInfo, PresenceManager, presence_manager


class FakeWebSocket:
    def __init__(self):
        self.closed = []

    async def close(self, code=1000, reason=""):
        self.closed.append((code, reason))


def _old(seconds=120):
    return datetime.now(timezone.utc) - timedelta(seconds=seconds)


# ---------------------------------------------------------------------------
# PresenceManager
# ---------------------------------------------------------------------------

async def test_cleanup_expires_only_really_idle_connections():
    pm = PresenceManager()
    broadcasts = []

    async def broadcast(message):
        broadcasts.append(message)

    pm.set_broadcast_callback(broadcast)
    ws = FakeWebSocket()
    await pm.register(
        ConnectionInfo(
            connection_id="c1",
            user_id=1,
            ws_type="conversation",
            conversation_id=10,
            websocket=ws,
        )
    )

    # Heartbeat recente mantém a conexão viva.
    pm.get_connection("c1").last_heartbeat = _old()
    pm.update_heartbeat("c1")
    await pm.cleanup_stale(60)
    assert ws.closed == []
    assert pm.is_online(1)

    # Sem heartbeat, a conexão é encerrada com 1001.
    pm.get_connection("c1").last_heartbeat = _old()
    await pm.cleanup_stale(60)
    assert ws.closed == [(1001, "heartbeat_timeout")]
    assert not pm.is_online(1)
    assert [b["data"]["status"] for b in broadcasts] == ["online", "offline"]


async def test_presence_multi_connection_keeps_online_until_last():
    pm = PresenceManager()
    broadcasts = []

    async def broadcast(message):
        broadcasts.append(message)

    pm.set_broadcast_callback(broadcast)
    await pm.register(
        ConnectionInfo(
            connection_id="a",
            user_id=2,
            ws_type="conversation",
            conversation_id=1,
            websocket=FakeWebSocket(),
        )
    )
    await pm.register(
        ConnectionInfo(
            connection_id="b",
            user_id=2,
            ws_type="conversation",
            conversation_id=2,
            websocket=FakeWebSocket(),
        )
    )
    assert [b["data"]["status"] for b in broadcasts] == ["online"]

    await pm.unregister("a")
    assert pm.is_online(2)
    assert [b["data"]["status"] for b in broadcasts] == ["online"]

    await pm.unregister("b")
    assert not pm.is_online(2)
    assert [b["data"]["status"] for b in broadcasts] == ["online", "offline"]

    # Remoção duplicada é segura e não gera novo broadcast.
    await pm.unregister("b")
    assert [b["data"]["status"] for b in broadcasts] == ["online", "offline"]


async def test_cleanup_does_not_expire_externally_managed_connections():
    pm = PresenceManager()
    await pm.register(
        ConnectionInfo(
            connection_id="sio",
            user_id=3,
            ws_type="notification",
            conversation_id=None,
            websocket=None,
        )
    )
    pm.get_connection("sio").last_heartbeat = _old(3600)
    await pm.cleanup_stale(60)
    assert pm.is_online(3), "conexões gerenciadas pelo próprio ciclo de vida não expiram"


# ---------------------------------------------------------------------------
# Helpers dos endpoints
# ---------------------------------------------------------------------------

async def _register_and_login(base_url, prefix):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"
    username = f"{prefix}_{uuid.uuid4().hex[:8]}"
    password = "Str0ng!Pass"
    async with httpx.AsyncClient(base_url=base_url) as client:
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
        return resp.json()["access_token"], user_id


async def _setup_two_users(base_url):
    token1, user1_id = await _register_and_login(base_url, "hba")
    token2, user2_id = await _register_and_login(base_url, "hbb")
    async with httpx.AsyncClient(base_url=base_url) as client:
        headers1 = {"Authorization": f"Bearer {token1}"}
        headers2 = {"Authorization": f"Bearer {token2}"}
        resp = await client.post(
            "/friendships/request", headers=headers1, json={"addressee_id": user2_id}
        )
        assert resp.status_code == 201, resp.text
        friendship_id = resp.json()["id"]
        resp = await client.post(
            f"/friendships/{friendship_id}/accept", headers=headers2
        )
        assert resp.status_code == 200, resp.text
        resp = await client.post(
            "/conversations/", headers=headers1, json={"recipient_id": user2_id}
        )
        assert resp.status_code in (200, 201), resp.text
        return token1, user1_id, token2, user2_id, resp.json()["id"]


async def _recv_until(ws, wanted, timeout=5.0):
    deadline = time.time() + timeout
    while True:
        remaining = deadline - time.time()
        if remaining <= 0:
            raise AssertionError(f"evento {wanted} não recebido")
        data = json.loads(await asyncio.wait_for(ws.recv(), remaining))
        if data.get("type") == wanted:
            return data


async def _wait_connections(user_id, expected, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        connections = presence_manager.get_connections_for_user(user_id)
        if len(connections) == expected:
            return connections
        await asyncio.sleep(0.05)
    connections = presence_manager.get_connections_for_user(user_id)
    raise AssertionError(
        f"esperava {expected} conexões para o usuário {user_id}, encontrei {len(connections)}"
    )


def _recent_count(user_id, window=5):
    now = datetime.now(timezone.utc)
    return sum(
        1
        for info in presence_manager.get_connections_for_user(user_id).values()
        if (now - info.last_heartbeat).total_seconds() < window
    )


# ---------------------------------------------------------------------------
# Conversation WebSocket
# ---------------------------------------------------------------------------

async def test_conversation_heartbeat_ack_and_presence(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, user1_id, _, _, conv_id = await _setup_two_users(base_url)
    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"

    async with websockets.connect(uri) as ws:
        connections = await _wait_connections(user1_id, 1)
        info = next(iter(connections.values()))
        info.last_heartbeat = _old()

        await ws.send(json.dumps({"type": "heartbeat", "data": {"timestamp": 123456}}))
        ack = await _recv_until(ws, "heartbeat_ack")
        assert ack["data"]["timestamp"] == 123456
        assert (
            datetime.now(timezone.utc) - info.last_heartbeat
        ).total_seconds() < 5, "heartbeat deve atualizar last_heartbeat"

        # Evento desconhecido não conta como atividade.
        info.last_heartbeat = _old()
        marker = info.last_heartbeat
        await ws.send(json.dumps({"type": "unknown"}))
        error = await _recv_until(ws, "error")
        assert error["data"]["code"] == "UNKNOWN_EVENT"
        assert info.last_heartbeat == marker

        # Fluxo normal de mensagens continua funcionando.
        await ws.send(json.dumps({"type": "message", "content": "hello"}))
        message = await _recv_until(ws, "message")
        assert message["data"]["content"] == "hello"


async def test_conversation_heartbeats_are_independent_and_disconnect_keeps_presence(
    ws_server_port,
):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, user1_id, _, _, conv_id = await _setup_two_users(base_url)
    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?token={token1}"

    ws1 = await websockets.connect(uri)
    ws2 = await websockets.connect(uri)
    try:
        await _wait_connections(user1_id, 2)
        for info in presence_manager.get_connections_for_user(user1_id).values():
            info.last_heartbeat = _old()

        await ws1.send(json.dumps({"type": "heartbeat", "data": {"timestamp": 1}}))
        assert (await _recv_until(ws1, "heartbeat_ack"))["data"]["timestamp"] == 1
        assert _recent_count(user1_id) == 1, "heartbeat de uma conexão não afeta a outra"

        await ws2.send(json.dumps({"type": "heartbeat", "data": {"timestamp": 2}}))
        assert (await _recv_until(ws2, "heartbeat_ack"))["data"]["timestamp"] == 2
        assert _recent_count(user1_id) == 2

        # Desconectar um dispositivo não derruba a presença do outro.
        await ws1.close()
        await _wait_connections(user1_id, 1)
        assert presence_manager.is_online(user1_id)

        await ws2.close()
        await _wait_connections(user1_id, 0)
        assert not presence_manager.is_online(user1_id)
    finally:
        for ws in (ws1, ws2):
            try:
                await ws.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Notification WebSocket
# ---------------------------------------------------------------------------

async def test_notification_heartbeat_ack_without_notification(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token, user_id = await _register_and_login(base_url, "hbnotif")
    uri = f"ws://127.0.0.1:{port}/ws/notifications?token={token}"

    async with websockets.connect(uri) as ws:
        await _recv_until(ws, "unread_count")
        await _recv_until(ws, "presence:snapshot")

        connections = await _wait_connections(user_id, 1)
        info = next(iter(connections.values()))
        info.last_heartbeat = _old()

        await ws.send(json.dumps({"type": "heartbeat", "data": {"timestamp": 987}}))
        ack = await _recv_until(ws, "heartbeat_ack")
        assert ack["data"]["timestamp"] == 987
        assert (datetime.now(timezone.utc) - info.last_heartbeat).total_seconds() < 5

        # O heartbeat não pode gerar notificação nem contador de não lidas.
        try:
            raw = await asyncio.wait_for(ws.recv(), 0.3)
            data = json.loads(raw)
            assert data.get("type") not in (
                "unread_count",
                "notification",
                "new_notification",
            )
        except asyncio.TimeoutError:
            pass


# ---------------------------------------------------------------------------
# F1: a sessão só ocupa conexão do pool enquanto há transação aberta
# ---------------------------------------------------------------------------

async def test_session_releases_pool_connection_after_commit():
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from tests.conftest import TEST_DATABASE_URL

    engine = create_async_engine(TEST_DATABASE_URL, pool_size=1, max_overflow=0)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        session = Session()
        await session.execute(text("select 1"))
        assert engine.pool.checkedout() == 1

        await session.commit()
        assert engine.pool.checkedout() == 0, "commit devolve a conexão ao pool"

        # A sessão continua utilizável e re-adquire conexão sob demanda.
        await session.execute(text("select 1"))
        assert engine.pool.checkedout() == 1

        await session.close()
        assert engine.pool.checkedout() == 0
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# F7: validação das configurações de presença
# ---------------------------------------------------------------------------

def test_ws_presence_settings_defaults():
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    assert settings.WS_PRESENCE_TIMEOUT_SECONDS == 90
    assert settings.WS_PRESENCE_CLEANUP_INTERVAL_SECONDS == 15


def test_ws_presence_settings_accepts_valid_custom_values():
    from app.core.config import Settings

    settings = Settings(
        _env_file=None,
        WS_PRESENCE_TIMEOUT_SECONDS=120,
        WS_PRESENCE_CLEANUP_INTERVAL_SECONDS=5,
    )
    assert settings.WS_PRESENCE_TIMEOUT_SECONDS == 120
    assert settings.WS_PRESENCE_CLEANUP_INTERVAL_SECONDS == 5


@pytest.mark.parametrize(
    "timeout,cleanup",
    [
        (25, 15),   # igual ao intervalo de heartbeat do frontend
        (0, 15),    # timeout zero
        (-1, 15),   # timeout negativo
        (60, 0),    # cleanup zero
        (60, -5),   # cleanup negativo
    ],
)
def test_ws_presence_settings_rejects_invalid_values(timeout, cleanup):
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError) as excinfo:
        Settings(
            _env_file=None,
            WS_PRESENCE_TIMEOUT_SECONDS=timeout,
            WS_PRESENCE_CLEANUP_INTERVAL_SECONDS=cleanup,
        )
    assert "WS_PRESENCE" in str(excinfo.value)
