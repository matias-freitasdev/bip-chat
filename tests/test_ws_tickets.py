"""V2-2: tickets efêmeros e de uso único para autenticar WebSockets."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
import websockets

from app.websocket.tickets import WsTicketStore, ws_ticket_store
from tests.conftest import unique_email, unique_username


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

def test_ticket_is_single_use():
    store = WsTicketStore(ttl_seconds=30)
    ticket = store.issue(user_id=7, password_version=2)

    entry = store.consume(ticket)
    assert entry is not None
    assert entry.user_id == 7
    assert entry.password_version == 2
    assert store.consume(ticket) is None  # reutilização


def test_ticket_unknown_or_empty_is_rejected():
    store = WsTicketStore(ttl_seconds=30)
    assert store.consume("nao-existe") is None
    assert store.consume(None) is None
    assert store.consume("") is None


def test_ticket_expires():
    store = WsTicketStore(ttl_seconds=0)
    ticket = store.issue(user_id=1)
    assert store.consume(ticket) is None


def test_ticket_is_bound_to_user():
    store = WsTicketStore(ttl_seconds=30)
    first = store.issue(user_id=1)
    second = store.issue(user_id=2)
    assert store.consume(first).user_id == 1
    assert store.consume(second).user_id == 2


def test_ticket_is_not_stored_in_plain_text():
    store = WsTicketStore(ttl_seconds=30)
    ticket = store.issue(user_id=1)
    assert ticket not in store._tickets


def test_ticket_concurrent_consumption_has_single_winner():
    store = WsTicketStore(ttl_seconds=30)
    ticket = store.issue(user_id=1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: store.consume(ticket), range(2)))

    assert sum(1 for result in results if result is not None) == 1


# ---------------------------------------------------------------------------
# Endpoint e handshake
# ---------------------------------------------------------------------------

async def _register_and_login(base_url, prefix):
    email = unique_email(prefix)
    username = unique_username(prefix)
    async with httpx.AsyncClient(base_url=base_url) as http:
        resp = await http.post(
            "/users/register",
            json={"username": username, "email": email, "password": "Str0ng!Pass"},
        )
        assert resp.status_code == 201, resp.text
        user_id = resp.json()["id"]
        resp = await http.post(
            "/users/login", data={"username": email, "password": "Str0ng!Pass"}
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["access_token"], user_id, email


async def _get_ticket(base_url, token):
    async with httpx.AsyncClient(base_url=base_url) as http:
        resp = await http.post(
            "/ws/tickets", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["ticket"]


async def _setup_conversation(base_url):
    token1, user1_id, _ = await _register_and_login(base_url, "tk_a")
    token2, user2_id, _ = await _register_and_login(base_url, "tk_b")
    async with httpx.AsyncClient(base_url=base_url) as http:
        h1 = {"Authorization": f"Bearer {token1}"}
        h2 = {"Authorization": f"Bearer {token2}"}
        resp = await http.post(
            "/friendships/request", headers=h1, json={"addressee_id": user2_id}
        )
        await http.post(f"/friendships/{resp.json()['id']}/accept", headers=h2)
        resp = await http.post(
            "/conversations/", headers=h1, json={"recipient_id": user2_id}
        )
        return token1, user1_id, token2, user2_id, resp.json()["id"]


async def test_ticket_endpoint_requires_auth(ws_server_port):
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{ws_server_port}") as http:
        resp = await http.post("/ws/tickets")
    assert resp.status_code == 401


async def test_ticket_endpoint_returns_short_lived_ticket(ws_server_port):
    base_url = f"http://127.0.0.1:{ws_server_port}"
    token, _, _ = await _register_and_login(base_url, "tk_ttl")
    async with httpx.AsyncClient(base_url=base_url) as http:
        resp = await http.post(
            "/ws/tickets", headers={"Authorization": f"Bearer {token}"}
        )
    assert resp.status_code == 200
    assert resp.json()["ticket"]
    assert resp.json()["expires_in"] == 30


async def test_conversation_websocket_accepts_ticket(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)
    ticket = await _get_ticket(base_url, token1)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ticket}"
    async with websockets.connect(uri) as ws:
        await ws.send(json.dumps({"type": "message", "content": "via ticket"}))
        data = json.loads(await ws.recv())
        assert data["type"] == "message"
        assert data["data"]["content"] == "via ticket"


async def test_notification_websocket_accepts_ticket(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token, _, _ = await _register_and_login(base_url, "tk_notif")
    ticket = await _get_ticket(base_url, token)

    uri = f"ws://127.0.0.1:{port}/ws/notifications?ticket={ticket}"
    async with websockets.connect(uri) as ws:
        first = json.loads(await ws.recv())
        assert first["type"] == "unread_count"


async def test_ticket_cannot_be_reused(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)
    ticket = await _get_ticket(base_url, token1)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ticket}"
    async with websockets.connect(uri):
        pass

    with pytest.raises(Exception):
        async with websockets.connect(uri):
            pass


async def test_invalid_ticket_is_rejected(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket=invalido"
    with pytest.raises(Exception):
        async with websockets.connect(uri):
            pass


async def test_expired_ticket_is_rejected(ws_server_port, monkeypatch):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)

    monkeypatch.setattr(ws_ticket_store, "_ttl", 0)
    ticket = await _get_ticket(base_url, token1)
    monkeypatch.setattr(ws_ticket_store, "_ttl", 30)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ticket}"
    with pytest.raises(Exception):
        async with websockets.connect(uri):
            pass


async def test_ticket_of_non_participant_is_refused(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    _, _, _, _, conv_id = await _setup_conversation(base_url)
    outsider_token, _, _ = await _register_and_login(base_url, "tk_out")
    ticket = await _get_ticket(base_url, outsider_token)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ticket}"
    with pytest.raises(websockets.exceptions.ConnectionClosed) as excinfo:
        async with websockets.connect(uri) as ws:
            await ws.recv()
    closed = excinfo.value
    code = closed.rcvd.code if getattr(closed, "rcvd", None) else None
    assert code == 1003, f"código recebido: {code}"


async def test_ticket_invalidated_by_password_change(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, email, _, conv_id = await _setup_conversation(base_url)
    ticket = await _get_ticket(base_url, token1)

    # Troca de senha incrementa password_version.
    async with httpx.AsyncClient(base_url=base_url) as http:
        resp = await http.patch(
            "/profile/me/password",
            headers={"Authorization": f"Bearer {token1}"},
            json={"current_password": "Str0ng!Pass", "new_password": "Nova!Senha123"},
        )
        assert resp.status_code == 204, resp.text

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}?ticket={ticket}"
    with pytest.raises(Exception):
        async with websockets.connect(uri):
            pass


# ---------------------------------------------------------------------------
# Transporte por subprotocolo (não aparece na URL/logs de acesso)
# ---------------------------------------------------------------------------

async def test_conversation_websocket_accepts_ticket_subprotocol(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)
    ticket = await _get_ticket(base_url, token1)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}"
    async with websockets.connect(uri, subprotocols=[f"bip-ticket.{ticket}"]) as ws:
        await ws.send(json.dumps({"type": "message", "content": "via subprotocolo"}))
        data = json.loads(await ws.recv())
        assert data["type"] == "message"
        assert data["data"]["content"] == "via subprotocolo"


async def test_notification_websocket_accepts_ticket_subprotocol(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token, _, _ = await _register_and_login(base_url, "tk_sub")
    ticket = await _get_ticket(base_url, token)

    uri = f"ws://127.0.0.1:{port}/ws/notifications"
    async with websockets.connect(uri, subprotocols=[f"bip-ticket.{ticket}"]) as ws:
        first = json.loads(await ws.recv())
        assert first["type"] == "unread_count"


async def test_subprotocol_ticket_cannot_be_reused(ws_server_port):
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)
    ticket = await _get_ticket(base_url, token1)

    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}"
    async with websockets.connect(uri, subprotocols=[f"bip-ticket.{ticket}"]):
        pass

    with pytest.raises(Exception):
        async with websockets.connect(uri, subprotocols=[f"bip-ticket.{ticket}"]):
            pass


async def test_access_jwt_in_query_is_rejected(ws_server_port):
    """JWT válido na URL não autentica mais (fallback removido)."""
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)

    for path in (f"/ws/conversations/{conv_id}", "/ws/notifications"):
        with pytest.raises(Exception):
            async with websockets.connect(f"ws://127.0.0.1:{port}{path}?token={token1}"):
                pass


async def test_server_selects_a_subprotocol(ws_server_port):
    """O navegador exige um subprotocolo selecionado; o ticket nunca é refletido."""
    port = ws_server_port
    base_url = f"http://127.0.0.1:{port}"
    token1, _, _, _, conv_id = await _setup_conversation(base_url)
    uri = f"ws://127.0.0.1:{port}/ws/conversations/{conv_id}"

    # Cliente atual: oferece bip-v1 e o ticket -> negocia somente bip-v1.
    ticket = await _get_ticket(base_url, token1)
    async with websockets.connect(
        uri, subprotocols=["bip-v1", f"bip-ticket.{ticket}"]
    ) as ws:
        assert ws.subprotocol == "bip-v1"

    # Cliente antigo: oferece apenas o ticket -> nada é refletido, mas a
    # autenticação continua funcionando.
    ticket2 = await _get_ticket(base_url, token1)
    async with websockets.connect(
        uri, subprotocols=[f"bip-ticket.{ticket2}"]
    ) as ws:
        assert ws.subprotocol is None
        await ws.send(json.dumps({"type": "heartbeat", "data": {"timestamp": 1}}))
        assert json.loads(await ws.recv())["data"]["timestamp"] == 1

    # Protocolo desconhecido + ticket válido: nenhum protocolo é selecionado.
    ticket3 = await _get_ticket(base_url, token1)
    async with websockets.connect(
        uri, subprotocols=["protocolo-desconhecido", f"bip-ticket.{ticket3}"]
    ) as ws:
        assert ws.subprotocol is None
