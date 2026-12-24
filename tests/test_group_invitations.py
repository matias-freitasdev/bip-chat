import pytest
import uuid
from httpx import AsyncClient

from tests.conftest import unique_email, unique_username

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_username, base_email, password="Str0ng!Pass"):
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


async def _make_friends(client, base_user1, base_user2, password="Str0ng!Pass"):
    """Create two users, send friend request from user1 to user2, and accept."""
    headers1, user1_id = await _auth_header(client, base_user1, base_user1, password)
    headers2, user2_id = await _auth_header(client, base_user2, base_user2, password)
    resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
    assert resp.status_code == 201, f"Friend request failed: {resp.text}"
    friendship_id = resp.json()["id"]
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, f"Accept failed: {resp.text}"
    return headers1, user1_id, headers2, user2_id


async def _create_group(client, headers, name="Grupo Convite"):
    resp = await client.post("/groups/", headers=headers, json={"name": name})
    assert resp.status_code == 201, f"Create group failed: {resp.text}"
    return resp.json()["id"]


class TestGroupInvitations:
    """Testes de convites de grupo (REST)."""

    async def test_create_invitation(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi1a", "gi1b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={
            "invitee_id": user2_id,
        })
        assert resp.status_code == 201, f"Create invitation failed: {resp.text}"
        data = resp.json()
        assert data["group_id"] == str(group_id)
        assert data["inviter_id"] == user1_id
        assert data["invitee_id"] == user2_id
        assert data["status"] == "pending"

    async def test_create_invitation_without_auth(self, client):
        fake_id = uuid.uuid4()
        resp = await client.post(f"/groups/{fake_id}/invitations", json={"invitee_id": 1})
        assert resp.status_code == 401

    async def test_create_invitation_nonexistent_group(self, client):
        headers, _ = await _auth_header(client, "gi2a", "gi2a")
        fake_id = uuid.uuid4()
        resp = await client.post(f"/groups/{fake_id}/invitations", headers=headers, json={"invitee_id": 1})
        assert resp.status_code == 404

    async def test_create_invitation_nonexistent_invitee(self, client):
        headers, _ = await _auth_header(client, "gi3a", "gi3a")
        group_id = await _create_group(client, headers)
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers, json={"invitee_id": 99999})
        assert resp.status_code == 404

    async def test_create_invitation_self(self, client):
        headers, user_id = await _auth_header(client, "gi4a", "gi4a")
        group_id = await _create_group(client, headers)
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers, json={"invitee_id": user_id})
        assert resp.status_code == 400

    async def test_create_invitation_not_member(self, client):
        """Usuário que não é membro do grupo não pode convidar."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi5a", "gi5b")
        group_id = await _create_group(client, headers1)
        # user2 não é membro do grupo, tentar convidar user1
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers2, json={"invitee_id": user1_id})
        assert resp.status_code == 403

    async def test_create_invitation_not_friends(self, client):
        """Convite só pode ser entre amigos aceitos."""
        headers1, user1_id = await _auth_header(client, "gi6a", "gi6a")
        headers2, user2_id = await _auth_header(client, "gi6b", "gi6b")
        # Não são amigos
        group_id = await _create_group(client, headers1)
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp.status_code == 403

    async def test_create_invitation_idempotent(self, client):
        """Não criar convite duplicado pendente."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi7a", "gi7b")
        group_id = await _create_group(client, headers1)

        resp1 = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp1.status_code == 201
        id1 = resp1.json()["id"]

        resp2 = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp2.status_code == 200  # Retorna existente, não 201
        id2 = resp2.json()["id"]

        assert id1 == id2

    async def test_list_pending_invitations(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi8a", "gi8b")
        group_id = await _create_group(client, headers1)

        await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})

        resp = await client.get("/groups/invitations/pending", headers=headers2)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["invitee_id"] == user2_id
        assert data[0]["status"] == "pending"

    async def test_list_pending_invitations_empty(self, client):
        headers, _ = await _auth_header(client, "gi9a", "gi9a")
        resp = await client.get("/groups/invitations/pending", headers=headers)
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_accept_invitation(self, client):
        """Aceitar convite adiciona GroupMember e ConversationParticipant."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi10a", "gi10b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": True})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"

        # Verificar que user2 é membro do grupo
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        members = resp.json()
        member_ids = {m["user_id"] for m in members}
        assert user2_id in member_ids

    async def test_decline_invitation(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi11a", "gi11b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": False})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "declined"

        # user2 não deve ser membro do grupo
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        members = resp.json()
        member_ids = {m["user_id"] for m in members}
        assert user2_id not in member_ids

    async def test_respond_invitation_wrong_user(self, client):
        """Somente o convidado pode responder."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi12a", "gi12b")
        headers3, user3_id = await _auth_header(client, "gi12c", "gi12c")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        # user3 tenta responder o convite de user2
        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers3, json={"accept": True})
        assert resp.status_code == 403

    async def test_respond_invitation_nonexistent(self, client):
        headers, _ = await _auth_header(client, "gi13a", "gi13a")
        fake_id = uuid.uuid4()
        resp = await client.post(f"/groups/invitations/{fake_id}/respond", headers=headers, json={"accept": True})
        assert resp.status_code == 404

    async def test_respond_invitation_already_responded(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi14a", "gi14b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        # Primeiro responde (aceita)
        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": True})
        assert resp.status_code == 200

        # Tentar responder novamente
        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": False})
        assert resp.status_code == 400

    async def test_delete_invitation_by_creator(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi15a", "gi15b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        resp = await client.delete(f"/groups/invitations/{invitation_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar que não aparece mais nos pendentes
        resp = await client.get("/groups/invitations/pending", headers=headers2)
        assert len(resp.json()) == 0

    async def test_delete_invitation_not_creator(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gi16a", "gi16b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        # user2 (convidado) tenta excluir o convite criado por user1
        resp = await client.delete(f"/groups/invitations/{invitation_id}", headers=headers2)
        assert resp.status_code == 403

    async def test_delete_nonexistent_invitation(self, client):
        headers, _ = await _auth_header(client, "gi17a", "gi17a")
        fake_id = uuid.uuid4()
        resp = await client.delete(f"/groups/invitations/{fake_id}", headers=headers)
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Notificações automáticas de convites de grupo
    # ------------------------------------------------------------------

    async def test_create_invitation_creates_notification(self, client):
        """Criar convite de grupo deve notificar o convidado."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gin1a", "gin1b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp.status_code == 201

        # user2 (convidado) deve ter uma notificação group_invite_received
        resp = await client.get("/notifications/", headers=headers2)
        assert resp.status_code == 200
        notifications = resp.json()
        invites = [n for n in notifications if n["type"] == "group_invite_received"]
        assert len(invites) == 1
        assert invites[0]["recipient_id"] == user2_id
        assert invites[0]["actor_id"] == user1_id

    async def test_accept_invitation_creates_notification(self, client):
        """Aceitar convite de grupo deve notificar quem convidou."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gin2a", "gin2b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        # user2 aceita o convite
        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": True})
        assert resp.status_code == 200

        # user1 (convidador) deve ter uma notificação group_invite_accepted
        resp = await client.get("/notifications/", headers=headers1)
        assert resp.status_code == 200
        notifications = resp.json()
        accepted = [n for n in notifications if n["type"] == "group_invite_accepted"]
        assert len(accepted) == 1
        assert accepted[0]["recipient_id"] == user1_id
        assert accepted[0]["actor_id"] == user2_id

    async def test_decline_invitation_creates_notification(self, client):
        """Recusar convite de grupo deve notificar quem convidou."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gin3a", "gin3b")
        group_id = await _create_group(client, headers1)

        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        invitation_id = resp.json()["id"]

        # user2 recusa o convite
        resp = await client.post(f"/groups/invitations/{invitation_id}/respond", headers=headers2, json={"accept": False})
        assert resp.status_code == 200

        # user1 (convidador) deve ter uma notificação group_invite_rejected
        resp = await client.get("/notifications/", headers=headers1)
        assert resp.status_code == 200
        notifications = resp.json()
        rejected = [n for n in notifications if n["type"] == "group_invite_rejected"]
        assert len(rejected) == 1
        assert rejected[0]["recipient_id"] == user1_id
        assert rejected[0]["actor_id"] == user2_id

    async def test_group_invite_notification_idempotent(self, client):
        """Criar convite duplicado não deve criar notificação duplicada."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gin4a", "gin4b")
        group_id = await _create_group(client, headers1)

        # Primeiro convite
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp.status_code == 201

        # Segundo convite (mesmo grupo, mesmo convidado, pendente) - idempotente
        resp = await client.post(f"/groups/{group_id}/invitations", headers=headers1, json={"invitee_id": user2_id})
        assert resp.status_code == 200

        # user2 deve ter apenas 1 notificação group_invite_received
        resp = await client.get("/notifications/", headers=headers2)
        assert resp.status_code == 200
        notifications = resp.json()
        invites = [n for n in notifications if n["type"] == "group_invite_received"]
        assert len(invites) == 1


class TestGroupChannelAccessAfterInvitation:
    """Membro que entra por convite deve acessar todos os canais do grupo."""

    async def test_member_can_read_and_send_in_all_channels(self, client):
        headers_owner, owner_id, headers_member, member_id = await _make_friends(
            client, "gchacc_a", "gchacc_b"
        )
        headers_outsider, outsider_id = await _auth_header(
            client, "gchacc_c", "gchacc_c"
        )
        group_id = await _create_group(client, headers_owner, "Grupo Acesso Canais")

        # Categoria + canal criados ANTES de o membro entrar no grupo.
        resp = await client.post(
            f"/groups/{group_id}/categories",
            headers=headers_owner,
            json={"name": "Categoria Acesso"},
        )
        assert resp.status_code == 201, resp.text
        category_id = resp.json()["id"]

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers_owner,
            json={"name": "canal-acesso", "category_id": category_id},
        )
        assert resp.status_code == 201, resp.text
        conv_id = resp.json()["conversation_id"]

        # OWNER envia a primeira mensagem.
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers_owner,
            json={"content": "mensagem do owner"},
        )
        assert resp.status_code == 201, resp.text
        owner_message_id = resp.json()["id"]

        # MEMBER entra por convite.
        resp = await client.post(
            f"/groups/{group_id}/invitations",
            headers=headers_owner,
            json={"invitee_id": member_id},
        )
        assert resp.status_code == 201, resp.text
        invitation_id = resp.json()["id"]
        resp = await client.post(
            f"/groups/invitations/{invitation_id}/respond",
            headers=headers_member,
            json={"accept": True},
        )
        assert resp.status_code == 200, resp.text

        # MEMBER lê o histórico do canal.
        resp = await client.get(
            f"/conversations/{conv_id}/messages", headers=headers_member
        )
        assert resp.status_code == 200, resp.text
        assert [m["id"] for m in resp.json()] == [owner_message_id]

        # MEMBER envia mensagem no canal.
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers_member,
            json={"content": "mensagem do membro"},
        )
        assert resp.status_code == 201, resp.text
        member_message_id = resp.json()["id"]

        # OWNER recebe a mensagem do MEMBER no histórico.
        resp = await client.get(
            f"/conversations/{conv_id}/messages", headers=headers_owner
        )
        assert resp.status_code == 200, resp.text
        ids = [m["id"] for m in resp.json()]
        assert owner_message_id in ids
        assert member_message_id in ids

        # Usuário externo continua sem acesso (leitura e escrita).
        resp = await client.get(
            f"/conversations/{conv_id}/messages", headers=headers_outsider
        )
        assert resp.status_code == 403
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers_outsider,
            json={"content": "intruso"},
        )
        assert resp.status_code == 403

