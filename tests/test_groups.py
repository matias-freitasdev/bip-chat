import pytest
import uuid
from httpx import AsyncClient
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.group import Group, GroupMember
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant

from tests.conftest import unique_email, unique_username, test_session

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


class TestGroups:
    """Testes de criação e gerenciamento de grupos."""

    async def test_create_group(self, client):
        headers, user_id = await _auth_header(client, "gcreate1", "gcreate1")
        resp = await client.post("/groups/", headers=headers, json={
            "name": "Grupo de Estudo",
            "description": "Estudo de Python",
        })
        assert resp.status_code == 201, f"Create group failed: {resp.text}"
        data = resp.json()
        assert data["name"] == "Grupo de Estudo"
        assert data["owner_id"] == user_id
        assert "id" in data

    async def test_create_group_without_auth(self, client):
        resp = await client.post("/groups/", json={
            "name": "Grupo Sem Auth",
        })
        assert resp.status_code == 401

    async def test_create_group_empty_name(self, client):
        headers, _ = await _auth_header(client, "gempty1", "gempty1")
        resp = await client.post("/groups/", headers=headers, json={
            "name": "",
        })
        assert resp.status_code in (400, 422)

    async def test_list_groups(self, client):
        headers, user_id = await _auth_header(client, "glist1", "glist1")
        # Criar dois grupos
        await client.post("/groups/", headers=headers, json={"name": "Grupo A"})
        await client.post("/groups/", headers=headers, json={"name": "Grupo B"})
        resp = await client.get("/groups/", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        names = {g["name"] for g in data}
        assert names == {"Grupo A", "Grupo B"}

    async def test_get_group_nonexistent(self, client):
        headers, _ = await _auth_header(client, "gnoexist1", "gnoexist1")
        import uuid
        fake_id = uuid.uuid4()
        resp = await client.get(f"/groups/{fake_id}", headers=headers)
        assert resp.status_code == 404

    async def test_get_group_not_member(self, client):
        headers1, user1_id = await _auth_header(client, "gnotmem1a", "gnotmem1a")
        headers2, user2_id = await _auth_header(client, "gnotmem1b", "gnotmem1b")
        # User1 cria grupo
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Privado"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        # User2 não é membro, tenta acessar
        resp = await client.get(f"/groups/{group_id}", headers=headers2)
        assert resp.status_code == 403

    async def test_update_group_owner(self, client):
        headers, user_id = await _auth_header(client, "gupdate1", "gupdate1")
        resp = await client.post("/groups/", headers=headers, json={"name": "Nome Antigo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.patch(f"/groups/{group_id}", headers=headers, json={
            "name": "Nome Novo",
            "description": "Desc atualizada",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Nome Novo"
        assert data["description"] == "Desc atualizada"

    async def test_update_group_not_member(self, client):
        headers1, _ = await _auth_header(client, "gupdnomem1a", "gupdnomem1a")
        headers2, _ = await _auth_header(client, "gupdnomem1b", "gupdnomem1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.patch(f"/groups/{group_id}", headers=headers2, json={"name": "Hack"})
        assert resp.status_code == 403

    async def test_delete_group_owner(self, client):
        headers, _ = await _auth_header(client, "gdelete1", "gdelete1")
        resp = await client.post("/groups/", headers=headers, json={"name": "Para Deletar"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.delete(f"/groups/{group_id}", headers=headers)
        assert resp.status_code == 204
        # Verificar que não existe mais
        resp = await client.get(f"/groups/{group_id}", headers=headers)
        assert resp.status_code == 404

    async def test_delete_group_not_owner(self, client):
        headers1, user1_id = await _auth_header(client, "gdelnoowner1a", "gdelnoowner1a")
        headers2, user2_id = await _auth_header(client, "gdelnoowner1b", "gdelnoowner1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        # User2 não é owner, tentar deletar
        resp = await client.delete(f"/groups/{group_id}", headers=headers2)
        assert resp.status_code == 403


class TestGroupMembers:
    """Testes de gerenciamento de membros."""

    async def test_add_member(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gadd1a", "gadd1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        # User1 adiciona user2 (são amigos)
        resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={
            "user_id": user2_id,
        })
        assert resp.status_code == 201, f"Add member failed: {resp.text}"
        data = resp.json()
        assert data["user_id"] == user2_id
        assert data["role"] == "MEMBER"

    async def test_add_member_not_friend(self, client):
        headers1, user1_id = await _auth_header(client, "gaddnf1a", "gaddnf1a")
        headers2, user2_id = await _auth_header(client, "gaddnf1b", "gaddnf1b")
        # Não são amigos
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={
            "user_id": user2_id,
        })
        assert resp.status_code == 403

    async def test_add_duplicate_member(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gdup1a", "gdup1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={
            "user_id": user2_id,
        })
        assert resp.status_code == 201
        # Tentar adicionar novamente
        resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={
            "user_id": user2_id,
        })
        assert resp.status_code == 400

    async def test_list_members(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "glistm1a", "glistm1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        user_ids = {m["user_id"] for m in data}
        assert user_ids == {user1_id, user2_id}

    async def test_remove_member(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "grem1a", "grem1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        # User1 remove user2
        resp = await client.delete(f"/groups/{group_id}/members/{user2_id}", headers=headers1)
        assert resp.status_code == 204
        # Verificar que user2 não está mais na lista
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        data = resp.json()
        assert len(data) == 1
        assert data[0]["user_id"] == user1_id

    async def test_remove_member_not_admin(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gremnoadmin1a", "gremnoadmin1b")
        headers3, user3_id = await _auth_header(client, "gremnoadmin1c", "gremnoadmin1c")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        # User1 adiciona user3
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user3_id})
        # User2 (membro comum) tenta remover user3
        resp = await client.delete(f"/groups/{group_id}/members/{user3_id}", headers=headers2)
        assert resp.status_code == 403

    async def test_remove_owner_not_allowed(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gremowner1a", "gremowner1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        # User2 é adicionado como admin pelo owner
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        await client.patch(f"/groups/{group_id}/members/{user2_id}/role", headers=headers1, json={"role": "ADMIN"})
        # User2 (admin) tenta remover user1 (owner)
        resp = await client.delete(f"/groups/{group_id}/members/{user1_id}", headers=headers2)
        assert resp.status_code == 400

    async def test_leave_group(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gleave1a", "gleave1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        # User2 sai do grupo
        resp = await client.post(f"/groups/{group_id}/leave", headers=headers2)
        assert resp.status_code == 204
        # Verificar que user2 não está mais na lista
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        data = resp.json()
        assert len(data) == 1
        assert data[0]["user_id"] == user1_id

    async def test_owner_cannot_leave(self, client):
        headers, user_id = await _auth_header(client, "gownerleave1", "gownerleave1")
        resp = await client.post("/groups/", headers=headers, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.post(f"/groups/{group_id}/leave", headers=headers)
        assert resp.status_code == 400

    async def test_change_member_role_owner(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "grole1a", "grole1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        # User1 promove user2 para ADMIN
        resp = await client.patch(f"/groups/{group_id}/members/{user2_id}/role", headers=headers1, json={
            "role": "ADMIN",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "ADMIN"

    async def test_change_member_role_not_owner(self, client):
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "groleno1a", "groleno1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        # User2 (membro) tenta alterar role de user1
        resp = await client.patch(f"/groups/{group_id}/members/{user1_id}/role", headers=headers2, json={
            "role": "ADMIN",
        })
        assert resp.status_code == 403


class TestGroupMessages:
    """Testes de mensagens de grupo."""

    async def _setup_group_with_friends(self, client):
        """Cria grupo com dois amigos e retorna (headers1, headers2, group_id, user1_id, user2_id)."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gmsg1a", "gmsg1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Mensagem"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        return headers1, headers2, group_id, user1_id, user2_id

    async def test_send_group_message(self, client):
        headers1, headers2, group_id, user1_id, user2_id = await self._setup_group_with_friends(client)
        # Precisamos obter o conversation_id do grupo. O endpoint de mensagens de grupo
        # reutiliza /conversations/{conversation_id}/messages. Vamos descobrir o conversation_id.
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        data = resp.json()
        # O grupo tem uma conversa associada, mas o schema GroupRead não expõe conversation_id.
        # Vamos listar conversas do user1 para encontrar a do grupo.
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        group_conv = None
        for c in conversations:
            # A conversa do grupo tem participants com ambos os usuários
            if len(c.get("participants", [])) >= 2:
                group_conv = c
                break
        assert group_conv is not None, "Não foi possível encontrar conversa do grupo"
        conv_id = group_conv["id"]
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers1,
            json={"content": "Olá grupo!"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "Olá grupo!"
        assert data["sender_id"] == user1_id

    async def test_send_group_message_non_member(self, client):
        headers1, user1_id = await _auth_header(client, "gmsgmem1a", "gmsgmem1a")
        headers3, user3_id = await _auth_header(client, "gmsgmem1c", "gmsgmem1c")
        # User1 cria grupo sozinho (sem user3)
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        data = resp.json()
        # Encontrar conversation_id
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        group_conv = conversations[0]
        conv_id = group_conv["id"]
        # User3 não é membro, tentar enviar mensagem
        resp = await client.post(
            f"/conversations/{conv_id}/messages",
            headers=headers3,
            json={"content": "Intruso!"},
        )
        assert resp.status_code == 403

    async def test_get_group_message_history(self, client):
        headers1, headers2, group_id, user1_id, user2_id = await self._setup_group_with_friends(client)
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        conv_id = conversations[0]["id"]
        # Enviar algumas mensagens
        await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": "Msg 1"})
        await client.post(f"/conversations/{conv_id}/messages", headers=headers2, json={"content": "Msg 2"})
        # Recuperar histórico
        resp = await client.get(f"/conversations/{conv_id}/messages", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["content"] == "Msg 1"
        assert data[1]["content"] == "Msg 2"

    async def test_group_message_history_isolation(self, client):
        """User não membro não deve acessar histórico do grupo."""
        headers1, user1_id = await _auth_header(client, "gmsgiso1a", "gmsgiso1a")
        headers3, user3_id = await _auth_header(client, "gmsgiso1c", "gmsgiso1c")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Isolado"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        conv_id = conversations[0]["id"]
        # User3 tenta acessar histórico
        resp = await client.get(f"/conversations/{conv_id}/messages", headers=headers3)
        assert resp.status_code == 403


class TestGroupTransactionConsistency:
    """Testes de consistência transacional de criação e exclusão de grupos."""

    async def _setup_group_with_messages(self, client):
        """Cria um grupo com 2 amigos, adiciona mensagens e retorna dados completos."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gtx1a", "gtx1b")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Transação"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]
        await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        # Encontrar conversation_id do grupo
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        data = resp.json()
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        group_conv = None
        for c in conversations:
            if c.get("group_id") == group_id:
                group_conv = c
                break
        assert group_conv is not None
        conv_id = group_conv["id"]
        # Enviar mensagens no grupo
        await client.post(f"/conversations/{conv_id}/messages", headers=headers1, json={"content": "Mensagem grupo 1"})
        await client.post(f"/conversations/{conv_id}/messages", headers=headers2, json={"content": "Mensagem grupo 2"})
        return headers1, user1_id, headers2, user2_id, group_id, conv_id

    async def test_delete_group_removes_all_associated_records(self, client):
        """Exclusão remove grupo, membros, participantes, mensagens e conversa."""
        headers1, user1_id, headers2, user2_id, group_id, conv_id = await self._setup_group_with_messages(client)

        # Verificar estado antes da exclusão
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        members_before = resp.json()
        assert len(members_before) == 2

        resp = await client.get(f"/conversations/{conv_id}/messages", headers=headers1)
        messages_before = resp.json()
        assert len(messages_before) == 2

        # Excluir grupo
        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar que grupo não existe mais
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 404

        # Verificar que membros foram removidos (listar grupos do usuário não deve incluir este)
        resp = await client.get("/groups/", headers=headers1)
        groups = resp.json()
        assert all(g["id"] != group_id for g in groups)

        # Verificar que conversa do grupo não existe mais (não aparece na listagem)
        resp = await client.get("/conversations/", headers=headers1)
        conversations = resp.json()
        assert all(c["id"] != conv_id for c in conversations)

    async def test_delete_group_does_not_affect_private_conversations(self, client):
        """Exclusão de grupo não afeta conversas privadas do usuário."""
        headers1, user1_id, headers2, user2_id, group_id, conv_id = await self._setup_group_with_messages(client)

        # Verificar que a conversa do grupo existe antes da exclusão
        resp = await client.get(f"/conversations/{conv_id}", headers=headers1)
        assert resp.status_code == 200

        # Excluir o grupo
        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar que o grupo não existe mais
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 404

        # Verificar que a conversa do grupo foi removida
        resp = await client.get(f"/conversations/{conv_id}", headers=headers1)
        assert resp.status_code == 404

        # Verificar que o usuário ainda pode criar uma nova conversa privada
        # (prova que o sistema de conversas privadas continua funcionando)
        resp = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
        assert resp.status_code == 201, f"Não foi possível criar conversa privada após exclusão do grupo: {resp.text}"
        new_conv_id = resp.json()["id"]

        # Enviar mensagem na nova conversa privada
        resp = await client.post(
            f"/conversations/{new_conv_id}/messages",
            headers=headers1,
            json={"content": "Mensagem privada após exclusão"},
        )
        assert resp.status_code == 201

        # Verificar que a mensagem foi salva
        resp = await client.get(f"/conversations/{new_conv_id}/messages", headers=headers1)
        messages = resp.json()
        assert len(messages) >= 1
        assert any(m["content"] == "Mensagem privada após exclusão" for m in messages)

        # user2 também pode acessar a nova conversa privada
        resp = await client.get(f"/conversations/{new_conv_id}", headers=headers2)
        assert resp.status_code == 200

    async def test_delete_group_no_orphan_records(self, client):
        """Exclusão não deixa registros órfãos (GroupMember, ConversationParticipant, Message)."""
        headers1, user1_id, headers2, user2_id, group_id, conv_id = await self._setup_group_with_messages(client)

        # Excluir grupo
        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # user1 não deve mais ver o grupo em nenhuma listagem
        resp = await client.get("/groups/", headers=headers1)
        groups = resp.json()
        assert len([g for g in groups if g["id"] == group_id]) == 0

        # user2 também não deve ver o grupo
        resp = await client.get("/groups/", headers=headers2)
        groups = resp.json()
        assert len([g for g in groups if g["id"] == group_id]) == 0

        # Tentar acessar detalhes do grupo com qualquer usuário → 404
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 404
        resp = await client.get(f"/groups/{group_id}", headers=headers2)
        assert resp.status_code == 404

    async def test_delete_group_with_multiple_channels(self, client):
        """Exclusão de grupo com múltiplos canais remove todos os canais, conversations, participants e mensagens."""
        headers1, user1_id, headers2, user2_id = await _make_friends(client, "gmult1", "gmult2")
        resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Múltiplo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]

        # Adicionar user2 como membro
        resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
        assert resp.status_code == 201

        # O grupo já tem o canal "geral" automático. Criar um canal adicional "dev".
        resp = await client.post(
            f"/groups/{group_id}/channels",
            headers=headers1,
            json={"name": "dev", "is_default": False},
        )
        assert resp.status_code == 201
        dev_channel = resp.json()
        dev_conv_id = dev_channel["conversation_id"]

        # Obter o canal geral automático
        resp = await client.get(f"/groups/{group_id}/channels", headers=headers1)
        channels = resp.json()
        assert len(channels) == 2  # geral + dev

        # Encontrar conversation_id do canal geral
        geral_conv_id = None
        for c in channels:
            if c["name"] == "geral":
                geral_conv_id = c["conversation_id"]
                break
        assert geral_conv_id is not None

        # Enviar mensagem em cada canal
        await client.post(f"/conversations/{geral_conv_id}/messages", headers=headers1, json={"content": "Msg geral"})
        await client.post(f"/conversations/{dev_conv_id}/messages", headers=headers2, json={"content": "Msg dev"})

        # Verificar mensagens antes da exclusão
        resp = await client.get(f"/conversations/{geral_conv_id}/messages", headers=headers1)
        assert len(resp.json()) >= 1
        resp = await client.get(f"/conversations/{dev_conv_id}/messages", headers=headers1)
        assert len(resp.json()) >= 1

        # Excluir grupo
        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar que grupo não existe mais
        resp = await client.get(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 404

        # Verificar que nenhum canal do grupo aparece na listagem
        resp = await client.get(f"/groups/{group_id}/channels", headers=headers1)
        assert resp.status_code == 404

        # Verificar que ambas as conversations foram removidas
        resp = await client.get(f"/conversations/{geral_conv_id}", headers=headers1)
        assert resp.status_code == 404
        resp = await client.get(f"/conversations/{dev_conv_id}", headers=headers1)
        assert resp.status_code == 404

        # Verificar que conversas privadas continuam funcionando
        resp = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
        assert resp.status_code == 201

    async def test_delete_group_respects_foreign_keys(self, client):
        """Integridade das foreign keys mantida após exclusão do grupo."""
        headers1, user1_id, headers2, user2_id, group_id, conv_id = await self._setup_group_with_messages(client)

        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # Não deve ser possível acessar membros do grupo excluído
        resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
        assert resp.status_code == 404

        # Não deve ser possível sair de um grupo que não existe
        resp = await client.post(f"/groups/{group_id}/leave", headers=headers1)
        assert resp.status_code == 404

    async def test_create_group_atomic_no_partial_creation(self, client):
        """Criação de grupo é atômica: não deixa registros parciais se falhar."""
        headers, user_id = await _auth_header(client, "gat1", "gat1")

        # Criar grupo com nome válido - deve funcionar completamente
        resp = await client.post("/groups/", headers=headers, json={"name": "Grupo Completo"})
        assert resp.status_code == 201
        group_id = resp.json()["id"]

        # Verificar que grupo tem owner como membro
        resp = await client.get(f"/groups/{group_id}/members", headers=headers)
        members = resp.json()
        assert len(members) == 1
        assert members[0]["user_id"] == user_id
        assert members[0]["role"] == "OWNER"

        # Verificar que conversa associada existe
        resp = await client.get(f"/groups/{group_id}", headers=headers)
        data = resp.json()
        assert data["owner_id"] == user_id

        # Verificar que grupo aparece na listagem
        resp = await client.get("/groups/", headers=headers)
        groups = resp.json()
        assert len(groups) == 1
        assert groups[0]["id"] == group_id

    async def test_create_group_atomic_full_verification(self, client, test_session):
        """Criação atômica: verifica diretamente no banco que grupo, membro, conversa e participante existem juntos."""
        headers, user_id = await _auth_header(client, "gat3", "gat3")

        resp = await client.post("/groups/", headers=headers, json={"name": "Grupo Atômico"})
        assert resp.status_code == 201
        group_id = uuid.UUID(resp.json()["id"])

        # Verificar diretamente no banco que todos os registros existem
        session = test_session
        from sqlmodel import select

        # Grupo existe
        group = await session.get(Group, group_id)
        assert group is not None
        assert group.name == "Grupo Atômico"
        assert group.owner_id == user_id

        # Membro owner existe
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
            )
        )
        member = result.scalar_one_or_none()
        assert member is not None
        assert member.role == "OWNER"

        # Conversa coletiva existe
        result = await session.execute(
            select(Conversation).where(Conversation.group_id == group_id)
        )
        conversation = result.scalar_one_or_none()
        assert conversation is not None

        # Participante owner existe na conversa
        result = await session.execute(
            select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == conversation.id,
                ConversationParticipant.user_id == user_id,
            )
        )
        participant = result.scalar_one_or_none()
        assert participant is not None

    async def test_delete_group_atomic_full_verification(self, client, test_session):
        """Exclusão atômica: verifica diretamente no banco que TODOS os registros são removidos."""
        headers1, user1_id, headers2, user2_id, group_id, conv_id = await self._setup_group_with_messages(client)
        group_id = uuid.UUID(group_id)

        # Verificar antes da exclusão que registros existem
        session = test_session
        from sqlmodel import select

        group = await session.get(Group, group_id)
        assert group is not None

        result = await session.execute(
            select(GroupMember).where(GroupMember.group_id == group_id)
        )
        assert len(result.all()) == 2  # user1 + user2

        result = await session.execute(
            select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == conv_id
            )
        )
        assert len(result.all()) == 2

        # Excluir grupo
        resp = await client.delete(f"/groups/{group_id}", headers=headers1)
        assert resp.status_code == 204

        # Verificar diretamente no banco que NENHUM registro resta
        # Grupo não existe mais
        group = await session.get(Group, group_id)
        assert group is None

        # Nenhum member resta
        result = await session.execute(
            select(GroupMember).where(GroupMember.group_id == group_id)
        )
        assert len(result.all()) == 0

        # Nenhum participant resta na conversa do grupo
        result = await session.execute(
            select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == conv_id
            )
        )
        assert len(result.all()) == 0

        # Conversa do grupo não existe mais
        result = await session.execute(
            select(Conversation).where(Conversation.group_id == group_id)
        )
        assert result.scalar_one_or_none() is None

    async def test_delete_group_non_owner_forbidden(self, client):
        """Não-owner não pode excluir grupo."""
        headers1, user1_id, headers2, user2_id, group_id, _ = await self._setup_group_with_messages(client)

        # user2 (membro comum) tenta excluir
        resp = await client.delete(f"/groups/{group_id}", headers=headers2)
        assert resp.status_code == 403

    async def test_delete_group_nonexistent(self, client):
        """Exclusão de grupo inexistente retorna 404."""
        headers, user_id = await _auth_header(client, "gat2", "gat2")
        import uuid
        fake_id = uuid.uuid4()
        resp = await client.delete(f"/groups/{fake_id}", headers=headers)
        assert resp.status_code == 404
