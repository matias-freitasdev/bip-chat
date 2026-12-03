import uuid
import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_username, base_email, password="password123"):
    email = f"{base_email}_{uuid.uuid4().hex[:8]}@test.com"
    username = f"{base_username}_{uuid.uuid4().hex[:8]}"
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
    headers1, user1_id = await _auth_header(client, base_user1, base_user1, password)
    headers2, user2_id = await _auth_header(client, base_user2, base_user2, password)
    resp = await client.post("/friendships/request", headers=headers1, json={"addressee_id": user2_id})
    assert resp.status_code == 201, f"Friend request failed: {resp.text}"
    friendship_id = resp.json()["id"]
    resp = await client.post(f"/friendships/{friendship_id}/accept", headers=headers2)
    assert resp.status_code == 200, f"Accept failed: {resp.text}"
    return headers1, user1_id, headers2, user2_id


async def test_dm_deduplication_no_duplicate_on_recreate(client):
    """Criar DM duas vezes com mesmo par deve retornar a mesma conversa (sem duplicata)."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "ddedup1a", "ddedup1b")

    # Primeira criação de DM
    resp = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
    assert resp.status_code == 201, f"Create DM failed: {resp.text}"
    conv1_id = resp.json()["id"]

    # Segunda criação de DM entre os mesmos usuários deve retornar a existente
    resp = await client.post("/conversations/", headers=headers1, json={"recipient_id": user2_id})
    assert resp.status_code == 201, f"Re-create DM failed: {resp.text}"
    conv2_id = resp.json()["id"]

    assert conv1_id == conv2_id, f"Duplicate DM created: {conv1_id} vs {conv2_id}"

    # Listar conversas do user1: deve haver apenas 1 DM com user2 (não duplicado)
    resp = await client.get("/conversations/", headers=headers1)
    assert resp.status_code == 200
    conversations = resp.json()
    dms_with_user2 = [c for c in conversations if c.get("other_user_id") == user2_id and not c.get("group_id")]
    assert len(dms_with_user2) == 1, f"Esperado 1 DM com user2, encontrado {len(dms_with_user2)}: {dms_with_user2}"


async def test_add_member_to_group_does_not_create_dm(client):
    """Adicionar membro a grupo não deve criar conversa privada (DM) duplicada entre eles."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "dnogrp1a", "dnogrp1b")

    # User1 cria grupo e adiciona user2
    resp = await client.post("/groups/", headers=headers1, json={"name": "Grupo Teste"})
    assert resp.status_code == 201
    group_id = resp.json()["id"]

    resp = await client.post(f"/groups/{group_id}/members", headers=headers1, json={"user_id": user2_id})
    assert resp.status_code == 201

    # Verificar que não existe DM entre user1 e user2 (eles são amigos mas nunca iniciaram DM)
    resp = await client.get("/conversations/", headers=headers1)
    assert resp.status_code == 200
    conversations = resp.json()
    dms_with_user2 = [c for c in conversations if c.get("other_user_id") == user2_id and not c.get("group_id")]
    assert len(dms_with_user2) == 0, f"Não deveria haver DM entre user1 e user2 após add_member, encontrado {len(dms_with_user2)}"

    # Verificar que user1 vê o grupo na lista de conversas (group_id preenchido)
    group_convs = [c for c in conversations if c.get("group_id")]
    assert len(group_convs) >= 1, "User1 deveria ver o grupo na lista de conversas"
