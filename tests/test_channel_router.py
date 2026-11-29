import pytest
import uuid
from httpx import AsyncClient

from tests.conftest import unique_email, unique_username, test_session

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


async def _create_group(client, headers, name="Grupo Teste"):
    """Create a group and return (group_id, owner_id)."""
    resp = await client.post("/groups/", headers=headers, json={"name": name})
    assert resp.status_code == 201, f"Create group failed: {resp.text}"
    return resp.json()["id"]


class TestChannelRouter:

    # ------------------------------------------------------------------
    # List channels
    # ------------------------------------------------------------------

    async def test_list_channels_as_owner(self, client):
        headers, owner_id = await _auth_header(client, "clist_owner", "clist_owner")
        group_id = await _create_group(client, headers, "Grupo List")

        resp = await client.get(f"/groups/{group_id}/channels", headers=headers)
        assert resp.status_code == 200, f"List channels failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)

    async def test_list_channels_as_member(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "clist_member_a", "clist_member_b"
        )
        group_id = await _create_group(client, headers1, "Grupo List Member")
        # Add user2 as member (user1 is owner)
        resp = await client.post(
            f"/groups/{group_id}/members",
            headers=headers1,
            json={"user_id": user2_id},
        )
        assert resp.status_code == 201

        resp = await client.get(f"/groups/{group_id}/channels", headers=headers2)
        assert resp.status_code == 200, f"List channels as member failed: {resp.text}"

    async def test_list_channels_non_member_blocked(self, client):
        headers1, user1_id = await _auth_header(client, "clist_nonmember_a", "clist_nonmember_a")
        headers2, user2_id = await _auth_header(client, "clist_nonmember_b", "clist_nonmember_b")
        group_id = await _create_group(client, headers1, "Grupo List Nonmember")

        resp = await client.get(f"/groups/{group_id}/channels", headers=headers2)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_list_channels_nonexistent_group(self, client):
        headers, _ = await _auth_header(client, "clist_ghost", "clist_ghost")
        fake_group_id = uuid.uuid4()

        resp = await client.get(f"/groups/{fake_group_id}/channels", headers=headers)
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Create channel
    # ------------------------------------------------------------------

    async def test_create_channel_as_owner(self, client):
        headers, owner_id = await _auth_header(client, "ccreate_owner", "ccreate_owner")
        group_id = await _create_group(client, headers, "Grupo Create")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "topic": "Canal de dev"},
        )
        assert resp.status_code == 201, f"Create channel failed: {resp.text}"
        data = resp.json()
        assert data["name"] == "dev"
        assert data["topic"] == "Canal de dev"
        assert data["is_default"] is False
        assert "id" in data
        assert "conversation_id" in data

    async def test_create_channel_as_member_blocked(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "ccreate_mem_a", "ccreate_mem_b"
        )
        group_id = await _create_group(client, headers1, "Grupo Create Member")
        # Add user2 as member
        resp = await client.post(
            f"/groups/{group_id}/members",
            headers=headers1,
            json={"user_id": user2_id},
        )
        assert resp.status_code == 201

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers2,
            json={"name": "dev"},
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_create_channel_duplicate_name_blocked(self, client):
        headers, owner_id = await _auth_header(client, "ccreate_dup", "ccreate_dup")
        group_id = await _create_group(client, headers, "Grupo Create Dup")

        # Create first channel (grupo já tem canal "geral" automático)
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev"},
        )
        assert resp.status_code == 201

        # Create second channel with same name
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev"},
        )
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}: {resp.text}"

    async def test_create_channel_nonexistent_group(self, client):
        headers, _ = await _auth_header(client, "ccreate_ghost", "ccreate_ghost")
        fake_group_id = uuid.uuid4()

        resp = await client.post(
            f"/groups/{fake_group_id}/channels",
            headers=headers,
            json={"name": "dev"},
        )
        assert resp.status_code == 404

    async def test_create_channel_invalid_payload(self, client):
        headers, _ = await _auth_header(client, "ccreate_invalid", "ccreate_invalid")
        group_id = await _create_group(client, headers, "Grupo Create Invalid")

        # Empty name
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": ""},
        )
        assert resp.status_code in (400, 422), f"Expected 400/422, got {resp.status_code}: {resp.text}"

        # Missing name
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={},
        )
        assert resp.status_code in (400, 422), f"Expected 400/422, got {resp.status_code}: {resp.text}"

    # ------------------------------------------------------------------
    # Get channel
    # ------------------------------------------------------------------

    async def test_get_channel(self, client):
        headers, owner_id = await _auth_header(client, "cget_owner", "cget_owner")
        group_id = await _create_group(client, headers, "Grupo Get")

        # Create a channel
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": True},
        )
        assert resp.status_code == 201
        channel_id = resp.json()["id"]

        resp = await client.get(f"/channels/{channel_id}", headers=headers)
        assert resp.status_code == 200, f"Get channel failed: {resp.text}"
        data = resp.json()
        assert data["id"] == str(channel_id)
        assert data["name"] == "dev"

    async def test_get_channel_non_member_blocked(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "cget_nonmem_a", "cget_nonmem_b"
        )
        group_id = await _create_group(client, headers1, "Grupo Get Nonmember")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers1,
            json={"name": "dev", "is_default": True},
        )
        channel_id = resp.json()["id"]

        resp = await client.get(f"/channels/{channel_id}", headers=headers2)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_get_channel_nonexistent(self, client):
        headers, _ = await _auth_header(client, "cget_ghost", "cget_ghost")
        fake_channel_id = uuid.uuid4()

        resp = await client.get(f"/channels/{fake_channel_id}", headers=headers)
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Update channel
    # ------------------------------------------------------------------

    async def test_update_channel_name(self, client):
        headers, owner_id = await _auth_header(client, "cupdate_owner", "cupdate_owner")
        group_id = await _create_group(client, headers, "Grupo Update")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]

        resp = await client.patch(
            f"/channels/{channel_id}",
            headers=headers,
            json={"name": "dev-atualizado"},
        )
        assert resp.status_code == 200, f"Update channel failed: {resp.text}"
        data = resp.json()
        assert data["name"] == "dev-atualizado"

    async def test_update_channel_topic(self, client):
        headers, owner_id = await _auth_header(client, "cupdate_topic", "cupdate_topic")
        group_id = await _create_group(client, headers, "Grupo Update Topic")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]

        resp = await client.patch(
            f"/channels/{channel_id}",
            headers=headers,
            json={"topic": "Novo tópico"},
        )
        assert resp.status_code == 200, f"Update topic failed: {resp.text}"
        data = resp.json()
        assert data["topic"] == "Novo tópico"

    async def test_update_channel_by_member_blocked(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "cupdate_mem_a", "cupdate_mem_b"
        )
        group_id = await _create_group(client, headers1, "Grupo Update Member")
        resp = await client.post(
            f"/groups/{group_id}/members",
            headers=headers1,
            json={"user_id": user2_id},
        )
        assert resp.status_code == 201

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers1,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]

        resp = await client.patch(
            f"/channels/{channel_id}",
            headers=headers2,
            json={"name": "dev-atualizado"},
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_update_default_channel_blocked(self, client):
        headers, owner_id = await _auth_header(client, "cupdate_default", "cupdate_default")
        group_id = await _create_group(client, headers, "Grupo Update Default")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": True},
        )
        channel_id = resp.json()["id"]

        resp = await client.patch(
            f"/channels/{channel_id}",
            headers=headers,
            json={"name": "geral-novo"},
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_update_channel_nonexistent(self, client):
        headers, _ = await _auth_header(client, "cupdate_ghost", "cupdate_ghost")
        fake_channel_id = uuid.uuid4()

        resp = await client.patch(
            f"/channels/{fake_channel_id}",
            headers=headers,
            json={"name": "dev"},
        )
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Delete channel
    # ------------------------------------------------------------------

    async def test_delete_channel(self, client):
        headers, owner_id = await _auth_header(client, "cdelete_owner", "cdelete_owner")
        group_id = await _create_group(client, headers, "Grupo Delete")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]

        resp = await client.delete(f"/channels/{channel_id}", headers=headers)
        assert resp.status_code == 204, f"Delete channel failed: {resp.text}"

        # Canal "dev" excluído, apenas o canal "geral" automático permanece
        resp = await client.get(f"/groups/{group_id}/channels", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "geral"

    async def test_delete_default_channel_blocked(self, client):
        headers, owner_id = await _auth_header(client, "cdelete_default", "cdelete_default")
        group_id = await _create_group(client, headers, "Grupo Delete Default")

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": True},
        )
        channel_id = resp.json()["id"]

        resp = await client.delete(f"/channels/{channel_id}", headers=headers)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_delete_channel_by_member_blocked(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "cdelete_mem_a", "cdelete_mem_b"
        )
        group_id = await _create_group(client, headers1, "Grupo Delete Member")
        resp = await client.post(
            f"/groups/{group_id}/members",
            headers=headers1,
            json={"user_id": user2_id},
        )
        assert resp.status_code == 201

        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers1,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]

        resp = await client.delete(f"/channels/{channel_id}", headers=headers2)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

    async def test_delete_channel_nonexistent(self, client):
        headers, _ = await _auth_header(client, "cdelete_ghost", "cdelete_ghost")
        fake_channel_id = uuid.uuid4()

        resp = await client.delete(f"/channels/{fake_channel_id}", headers=headers)
        assert resp.status_code == 404

    # ------------------------------------------------------------------
    # Isolation between groups
    # ------------------------------------------------------------------

    async def test_isolation_between_groups(self, client):
        headers1, user1_id = await _auth_header(client, "ciso_a", "ciso_a")
        headers2, user2_id = await _auth_header(client, "ciso_b", "ciso_b")

        group1_id = await _create_group(client, headers1, "Grupo Iso 1")
        group2_id = await _create_group(client, headers2, "Grupo Iso 2")

        await client.post(
            f"/groups/{group1_id}/channels",
            headers=headers1,
            json={"name": "dev", "is_default": True},
        )
        await client.post(
            f"/groups/{group2_id}/channels",
            headers=headers2,
            json={"name": "dev", "is_default": True},
        )

        resp1 = await client.get(f"/groups/{group1_id}/channels", headers=headers1)
        resp2 = await client.get(f"/groups/{group2_id}/channels", headers=headers2)
        assert resp1.status_code == 200
        assert resp2.status_code == 200
        data1 = resp1.json()
        data2 = resp2.json()
        assert len(data1) == 2  # geral (automático) + dev (criado)
        assert len(data2) == 2  # geral (automático) + dev (criado)
        names1 = {c["name"] for c in data1}
        names2 = {c["name"] for c in data2}
        assert names1 == {"geral", "dev"}
        assert names2 == {"geral", "dev"}
        assert all(c["group_id"] == str(group1_id) for c in data1)
        assert all(c["group_id"] == str(group2_id) for c in data2)

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def test_channels_require_auth(self, client):
        """Endpoints de canal requerem autenticação."""
        resp = await client.get("/groups/00000000-0000-0000-0000-000000000000/channels")
        assert resp.status_code == 401

        resp = await client.post("/groups/00000000-0000-0000-0000-000000000000/channels", json={"name": "x"})
        assert resp.status_code == 401

        resp = await client.get("/channels/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 401

        resp = await client.patch("/channels/00000000-0000-0000-0000-000000000000", json={"name": "x"})
        assert resp.status_code == 401

        resp = await client.delete("/channels/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 401

    # ------------------------------------------------------------------
    # DMs still work
    # ------------------------------------------------------------------

    async def test_dms_still_work(self, client):
        """Conversas privadas (DMs) continuam funcionando normalmente."""
        headers1, user1_id, headers2, user2_id = await _make_friends(
            client, "cdm_a", "cdm_b"
        )

        # Criar conversa privada
        resp = await client.post(
            "/conversations/",
            headers=headers1,
            json={"recipient_id": user2_id},
        )
        assert resp.status_code in (200, 201), f"Create DM failed: {resp.text}"
        conv_id = resp.json()["id"]

        # Listar conversas deve incluir a DM
        resp = await client.get("/conversations/", headers=headers1)
        assert resp.status_code == 200
        conversations = resp.json()
        assert any(c["id"] == conv_id for c in conversations)

        # Enviar mensagem na DM
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": "Oi"},
        )
        assert resp.status_code in (200, 201), f"Send DM message failed: {resp.text}"

    # ------------------------------------------------------------------
    # Orphan conversations not exposed as channels
    # ------------------------------------------------------------------

    async def test_orphan_conversation_not_exposed_as_channel(self, client):
        """Conversa sem canal (ex: DM ou conversa órfã) não aparece como canal."""
        headers, owner_id = await _auth_header(client, "corphan_owner", "corphan_owner")
        group_id = await _create_group(client, headers, "Grupo Orphan")

        # Criar um canal e depois excluí-lo -> conversation fica órfã
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers,
            json={"name": "dev", "is_default": False},
        )
        channel_id = resp.json()["id"]
        conversation_id = resp.json()["conversation_id"]

        resp = await client.delete(f"/channels/{channel_id}", headers=headers)
        assert resp.status_code == 204

        # Apenas o canal "geral" automático permanece na listagem
        resp = await client.get(f"/groups/{group_id}/channels", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "geral"

        # A conversa órfã não deve ser exposta como canal
        # (não há endpoint que liste conversas órfãs como canais)
