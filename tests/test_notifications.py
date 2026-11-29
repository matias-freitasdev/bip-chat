import pytest
import uuid
from httpx import AsyncClient

from tests.conftest import unique_email, unique_username

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_username, base_email, password="password123"):
    """Register a user, log in, and return (headers, user_id)."""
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


async def _make_friends(client, base_user1, base_user2, password="password123"):
    """Create two users, send friend request from user1 to user2, and accept."""
    headers1, user1_id = await _auth_header(client, base_user1, base_user1, password)
    headers2, user2_id = await _auth_header(client, base_user2, base_user2, password)
    resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
    assert resp.status_code == 201, f"Friend request failed: {resp.text}"
    friendship_id = resp.json()["id"]
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, f"Accept failed: {resp.text}"
    return headers1, user1_id, headers2, user2_id


class TestNotifications:
    """Testes de notificações (REST)."""

    async def test_create_notification(self, client):
        headers1, user1_id = await _auth_header(client, "n1a", "n1a")

        # Usuário cria notificação para si mesmo (permitido)
        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Nova solicitação de amizade",
            "content": "Alguém quer ser seu amigo",
            "event_source_id": str(user1_id),
            "event_source_type": "friend_request",
        })
        assert resp.status_code == 201, f"Create notification failed: {resp.text}"
        data = resp.json()
        assert data["recipient_id"] == user1_id
        assert data["type"] == "friend_request"
        assert data["read"] is False

    async def test_create_notification_without_auth(self, client):
        resp = await client.post("/notifications/", json={
            "recipient_id": 1,
            "type": "test",
            "title": "Test",
            "content": "Test",
            "event_source_id": "1",
            "event_source_type": "test",
        })
        assert resp.status_code == 401

    async def test_create_notification_nonexistent_recipient(self, client):
        headers, user_id = await _auth_header(client, "n2a", "n2a")
        # Tentar criar para usuário inexistente (não é o próprio)
        resp = await client.post("/notifications/", headers=headers, json={
            "recipient_id": 99999,
            "type": "test",
            "title": "Test",
            "content": "Test",
            "event_source_id": "1",
            "event_source_type": "test",
        })
        assert resp.status_code == 403  # Segurança: não é o próprio usuário

    async def test_create_notification_for_other_user_forbidden(self, client):
        """Segurança: não pode criar notificação para outro usuário."""
        headers1, user1_id = await _auth_header(client, "n3a", "n3a")
        headers2, user2_id = await _auth_header(client, "n3b", "n3b")

        # user1 tenta criar notificação para user2 (não permitido)
        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user2_id,
            "type": "friend_request",
            "title": "Notif falsa",
            "content": "Tentativa de spoofing",
            "event_source_id": "spoof_1",
            "event_source_type": "friend_request",
        })
        assert resp.status_code == 403

    async def test_list_notifications(self, client):
        headers1, user1_id = await _auth_header(client, "n4a", "n4a")

        # user1 cria duas notificações para si mesmo
        await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif 1",
            "content": "Conteúdo 1",
            "event_source_id": "evt1",
            "event_source_type": "friend_request",
        })
        await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "group_invite",
            "title": "Notif 2",
            "content": "Conteúdo 2",
            "event_source_id": "evt2",
            "event_source_type": "group_invite",
        })

        resp = await client.get("/notifications/", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    async def test_list_notifications_unread_only(self, client):
        headers1, user1_id = await _auth_header(client, "n5a", "n5a")

        await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif não lida",
            "content": "Conteúdo",
            "event_source_id": "evt_unread1",
            "event_source_type": "friend_request",
        })
        await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif lida",
            "content": "Conteúdo",
            "event_source_id": "evt_read1",
            "event_source_type": "friend_request",
        })

        # Marcar a segunda como lida
        resp = await client.get("/notifications/", headers=headers1)
        notifications = resp.json()
        read_notif = [n for n in notifications if n["title"] == "Notif lida"][0]
        await client.patch(f"/notifications/{read_notif['id']}/read", headers=headers1)

        resp = await client.get("/notifications/?unread_only=true", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["title"] == "Notif não lida"

    async def test_get_unread_count(self, client):
        headers1, user1_id = await _auth_header(client, "n6a", "n6a")

        # Inicialmente zero
        resp = await client.get("/notifications/unread-count", headers=headers1)
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

        # Criar 3 notificações não lidas para si mesmo
        for i in range(3):
            await client.post("/notifications/", headers=headers1, json={
                "recipient_id": user1_id,
                "type": "friend_request",
                "title": f"Notif {i}",
                "content": "Conteúdo",
                "event_source_id": f"evt_count_{i}",
                "event_source_type": "friend_request",
            })

        resp = await client.get("/notifications/unread-count", headers=headers1)
        assert resp.status_code == 200
        assert resp.json()["count"] == 3

    async def test_mark_notification_as_read(self, client):
        headers1, user1_id = await _auth_header(client, "n7a", "n7a")

        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif para ler",
            "content": "Conteúdo",
            "event_source_id": "evt_mark1",
            "event_source_type": "friend_request",
        })
        notif_id = resp.json()["id"]

        resp = await client.patch(f"/notifications/{notif_id}/read", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["read"] is True

    async def test_mark_notification_as_read_not_owner(self, client):
        headers1, user1_id = await _auth_header(client, "n8a", "n8a")
        headers2, user2_id = await _auth_header(client, "n8b", "n8b")

        # user1 cria notificação para si mesmo
        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif",
            "content": "Conteúdo",
            "event_source_id": "evt_mark2",
            "event_source_type": "friend_request",
        })
        notif_id = resp.json()["id"]

        # user2 tenta marcar como lida (não é o destinatário)
        resp = await client.patch(f"/notifications/{notif_id}/read", headers=headers2)
        assert resp.status_code == 404

    async def test_mark_notification_as_read_nonexistent(self, client):
        headers, _ = await _auth_header(client, "n9a", "n9a")
        resp = await client.patch("/notifications/99999/read", headers=headers)
        assert resp.status_code == 404

    async def test_mark_all_as_read(self, client):
        headers1, user1_id = await _auth_header(client, "n10a", "n10a")

        for i in range(3):
            await client.post("/notifications/", headers=headers1, json={
                "recipient_id": user1_id,
                "type": "friend_request",
                "title": f"Notif all {i}",
                "content": "Conteúdo",
                "event_source_id": f"evt_all_{i}",
                "event_source_type": "friend_request",
            })

        resp = await client.patch("/notifications/read-all", headers=headers1)
        assert resp.status_code == 200
        assert resp.json()["marked_count"] == 3

        # Verificar que não há mais não lidas
        resp = await client.get("/notifications/unread-count", headers=headers1)
        assert resp.json()["count"] == 0

    async def test_delete_notification(self, client):
        headers1, user1_id = await _auth_header(client, "n11a", "n11a")

        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Para deletar",
            "content": "Conteúdo",
            "event_source_id": "evt_del1",
            "event_source_type": "friend_request",
        })
        notif_id = resp.json()["id"]

        resp = await client.delete(f"/notifications/{notif_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar que não aparece mais
        resp = await client.get("/notifications/", headers=headers1)
        assert all(n["id"] != notif_id for n in resp.json())

    async def test_delete_notification_not_owner(self, client):
        headers1, user1_id = await _auth_header(client, "n12a", "n12a")
        headers2, user2_id = await _auth_header(client, "n12b", "n12b")

        # user1 cria notificação para si mesmo
        resp = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif",
            "content": "Conteúdo",
            "event_source_id": "evt_del2",
            "event_source_type": "friend_request",
        })
        notif_id = resp.json()["id"]

        # user2 tenta excluir (não é o destinatário)
        resp = await client.delete(f"/notifications/{notif_id}", headers=headers2)
        assert resp.status_code == 404

    async def test_delete_nonexistent_notification(self, client):
        headers, _ = await _auth_header(client, "n13a", "n13a")
        resp = await client.delete("/notifications/99999", headers=headers)
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Idempotência
    # ------------------------------------------------------------------

    async def test_notification_idempotency(self, client):
        """Mesmo event_source_type + event_source_id não deve criar duplicata."""
        headers1, user1_id = await _auth_header(client, "nid1a", "nid1a")

        event_source_id = "evt_idem_unique_123"

        resp1 = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif idempotente",
            "content": "Primeira",
            "event_source_id": event_source_id,
            "event_source_type": "friend_request",
        })
        assert resp1.status_code == 201
        id1 = resp1.json()["id"]

        # Segunda vez com mesma origem → deve retornar a existente (200)
        resp2 = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif idempotente",
            "content": "Segunda tentativa",
            "event_source_id": event_source_id,
            "event_source_type": "friend_request",
        })
        assert resp2.status_code == 200
        id2 = resp2.json()["id"]

        assert id1 == id2, "Idempotência: deve retornar o mesmo ID"

    async def test_notification_idempotency_different_source_id(self, client):
        """Diferente event_source_id deve criar notificações distintas."""
        headers1, user1_id = await _auth_header(client, "nid2a", "nid2a")

        resp1 = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif A",
            "content": "A",
            "event_source_id": "evt_diff_a",
            "event_source_type": "friend_request",
        })
        assert resp1.status_code == 201

        resp2 = await client.post("/notifications/", headers=headers1, json={
            "recipient_id": user1_id,
            "type": "friend_request",
            "title": "Notif B",
            "content": "B",
            "event_source_id": "evt_diff_b",
            "event_source_type": "friend_request",
        })
        assert resp2.status_code == 201

        resp = await client.get("/notifications/", headers=headers1)
        assert len(resp.json()) == 2

    # ------------------------------------------------------------------
    # Notificações automáticas de amizade
    # ------------------------------------------------------------------

    async def test_friend_request_creates_notification(self, client):
        """Enviar solicitação de amizade deve notificar o destinatário."""
        headers1, user1_id = await _auth_header(client, "nfa1a", "nfa1a")
        headers2, user2_id = await _auth_header(client, "nfa1b", "nfa1b")

        # user1 envia solicitação para user2
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201, f"Friend request failed: {resp.text}"

        # user2 deve ter uma notificação friend_request_received
        resp = await client.get("/notifications/", headers=headers2)
        assert resp.status_code == 200
        notifications = resp.json()
        friend_requests = [n for n in notifications if n["type"] == "friend_request_received"]
        assert len(friend_requests) == 1
        assert friend_requests[0]["recipient_id"] == user2_id
        assert friend_requests[0]["actor_id"] == user1_id

    async def test_friend_request_accepted_creates_notification(self, client):
        """Aceitar solicitação de amizade deve notificar quem enviou."""
        headers1, user1_id, headers2, user2_id = await self._make_friends_raw(client, "nfa2a", "nfa2a", accept=False)

        # user2 aceita a solicitação
        resp = await client.get("/friendships/requests/received", headers=headers2)
        requests = resp.json()
        friendship_id = requests[0]["id"]

        resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
        assert resp.status_code == 200

        # user1 deve ter uma notificação friend_request_accepted
        resp = await client.get("/notifications/", headers=headers1)
        assert resp.status_code == 200
        notifications = resp.json()
        accepted = [n for n in notifications if n["type"] == "friend_request_accepted"]
        assert len(accepted) == 1
        assert accepted[0]["recipient_id"] == user1_id
        assert accepted[0]["actor_id"] == user2_id

    async def test_friend_request_notification_idempotent(self, client):
        """Enviar solicitação duplicada não deve criar notificação duplicada."""
        headers1, user1_id = await _auth_header(client, "nfa3a", "nfa3a")
        headers2, user2_id = await _auth_header(client, "nfa3b", "nfa3b")

        # Primeira solicitação
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201

        # Segunda solicitação (mesma origem) - deve retornar a existente
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 200

        # user2 deve ter apenas 1 notificação friend_request_received
        resp = await client.get("/notifications/", headers=headers2)
        assert resp.status_code == 200
        notifications = resp.json()
        friend_requests = [n for n in notifications if n["type"] == "friend_request_received"]
        assert len(friend_requests) == 1

    async def test_friend_request_notification_is_per_recipient(self, client):
        """Notificação de solicitação deve ser isolada por destinatário."""
        headers1, user1_id = await _auth_header(client, "nfa4a", "nfa4a")
        headers2, user2_id = await _auth_header(client, "nfa4b", "nfa4b")
        headers3, user3_id = await _auth_header(client, "nfa4c", "nfa4c")

        # user1 envia para user2 e user3
        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        await client.post("/friendships/request", headers=headers1, json={"addressee_id": user3_id})

        # user2 deve ver apenas sua notificação
        resp = await client.get("/notifications/", headers=headers2)
        assert resp.status_code == 200
        notifications2 = resp.json()
        fr2 = [n for n in notifications2 if n["type"] == "friend_request_received"]
        assert len(fr2) == 1
        assert fr2[0]["recipient_id"] == user2_id

        # user3 deve ver apenas sua notificação
        resp = await client.get("/notifications/", headers=headers3)
        assert resp.status_code == 200
        notifications3 = resp.json()
        fr3 = [n for n in notifications3 if n["type"] == "friend_request_received"]
        assert len(fr3) == 1
        assert fr3[0]["recipient_id"] == user3_id

    # ------------------------------------------------------------------
    # Helper para criar amigos sem aceitar (para testes de notificação)
    # ------------------------------------------------------------------

    async def _make_friends_raw(self, client, base1, base2, accept=True, password="password123"):
        """Cria dois usuários e envia solicitação de amizade. Se accept=False, não aceita."""
        headers1, user1_id = await _auth_header(client, base1, base1, password)
        headers2, user2_id = await _auth_header(client, base2, base2, password)
        resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
        assert resp.status_code == 201, f"Friend request failed: {resp.text}"
        if accept:
            friendship_id = resp.json()["id"]
            await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
        return headers1, user1_id, headers2, user2_id

