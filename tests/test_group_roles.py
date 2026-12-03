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


async def _create_group(client, headers, name="Grupo Roles"):
    resp = await client.post("/groups/", headers=headers, json={"name": name})
    assert resp.status_code == 201, f"Group creation failed: {resp.text}"
    return resp.json()["id"]


async def _add_member(client, headers, group_id, user_id):
    resp = await client.post(f"/groups/{group_id}/members", headers=headers, json={"user_id": user_id})
    assert resp.status_code == 201, f"Add member failed: {resp.text}"
    return resp.json()


# ------------------------------------------------------------------
# CRUD de cargos
# ------------------------------------------------------------------


async def test_create_role_as_owner(client):
    """Owner pode criar cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_owner1", "cr_owner2")
    group_id = await _create_group(client, headers1)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Desenvolvedor",
        "color": "#3B82F6",
        "order": 1,
    })
    assert resp.status_code == 201, f"Create role failed: {resp.text}"
    data = resp.json()
    assert data["name"] == "Desenvolvedor"
    assert data["color"] == "#3B82F6"
    assert data["order"] == 1
    assert data["group_id"] == group_id


async def test_create_role_as_admin(client):
    """Admin pode criar cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_admin1", "cr_admin2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    # Promover user2 a ADMIN
    resp = await client.patch(
        f"/groups/{group_id}/members/{user2_id}/role",
        headers=headers1,
        json={"role": "ADMIN"},
    )
    assert resp.status_code == 200

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers2, json={
        "name": "Moderador",
        "color": "#10B981",
    })
    assert resp.status_code == 201, f"Admin create role failed: {resp.text}"


async def test_member_cannot_create_role(client):
    """MEMBER não pode criar cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_mem1", "cr_mem2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers2, json={
        "name": "CargoX",
        "color": "#FF0000",
    })
    assert resp.status_code == 403, f"Member should not create role: {resp.text}"


async def test_non_member_cannot_list_roles(client):
    """Não-membro não pode listar cargos."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_non1", "cr_non2")
    group_id = await _create_group(client, headers1)

    resp = await client.get(f"/groups/{group_id}/roles", headers=headers2)
    assert resp.status_code == 403


async def test_list_roles_as_member(client):
    """Membro pode listar cargos."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_list1", "cr_list2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)
    await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Veterano",
        "color": "#F59E0B",
    })

    resp = await client.get(f"/groups/{group_id}/roles", headers=headers2)
    assert resp.status_code == 200
    roles = resp.json()
    assert len(roles) == 1
    assert roles[0]["name"] == "Veterano"


async def test_edit_role_as_owner(client):
    """Owner pode editar cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_edit1", "cr_edit2")
    group_id = await _create_group(client, headers1)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Designer",
        "color": "#EC4899",
    })
    role_id = resp.json()["id"]

    resp = await client.patch(f"/groups/{group_id}/roles/{role_id}", headers=headers1, json={
        "name": "Designer UI/UX",
        "color": "#8B5CF6",
        "order": 5,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Designer UI/UX"
    assert data["color"] == "#8B5CF6"
    assert data["order"] == 5


async def test_member_cannot_edit_role(client):
    """MEMBER não pode editar cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_memedit1", "cr_memedit2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Recrutador",
        "color": "#6366F1",
    })
    role_id = resp.json()["id"]

    resp = await client.patch(f"/groups/{group_id}/roles/{role_id}", headers=headers2, json={
        "name": "Hacker",
    })
    assert resp.status_code == 403


async def test_delete_role_as_owner(client):
    """Owner pode excluir cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_del1", "cr_del2")
    group_id = await _create_group(client, headers1)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Temp",
        "color": "#000000",
    })
    role_id = resp.json()["id"]

    resp = await client.delete(f"/groups/{group_id}/roles/{role_id}", headers=headers1)
    assert resp.status_code == 204

    # Verificar que foi removido
    resp = await client.get(f"/groups/{group_id}/roles", headers=headers1)
    roles = resp.json()
    assert len(roles) == 0


async def test_delete_role_unassigns_members(client):
    """Excluir cargo remove atribuições sem excluir membros."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_delassign1", "cr_delassign2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Cooldown",
        "color": "#EF4444",
    })
    role_id = resp.json()["id"]

    # Atribuir cargo ao user2
    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )
    assert resp.status_code == 201
    assert len(resp.json()["roles"]) == 1

    # Excluir cargo
    resp = await client.delete(f"/groups/{group_id}/roles/{role_id}", headers=headers1)
    assert resp.status_code == 204

    # Verificar que user2 ainda é membro (sem cargo)
    resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
    members = resp.json()
    assert len(members) == 2  # owner + user2
    user2_member = [m for m in members if m["user_id"] == user2_id][0]
    assert user2_member["roles"] == []


# ------------------------------------------------------------------
# Atribuição de cargos
# ------------------------------------------------------------------


async def test_assign_role_to_member(client):
    """Owner pode atribuir cargo a membro."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_assign1", "cr_assign2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Dev",
        "color": "#3B82F6",
    })
    role_id = resp.json()["id"]

    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )
    assert resp.status_code == 201
    roles = resp.json()["roles"]
    assert len(roles) == 1
    assert roles[0]["id"] == role_id


async def test_remove_role_from_member(client):
    """Owner pode remover cargo de membro."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_rmassign1", "cr_rmassign2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "VIP",
        "color": "#F59E0B",
    })
    role_id = resp.json()["id"]

    # Atribuir
    await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )

    # Remover
    resp = await client.delete(
        f"/groups/{group_id}/members/{user2_id}/roles/{role_id}",
        headers=headers1,
    )
    assert resp.status_code == 200
    assert resp.json()["roles"] == []


async def test_member_cannot_assign_role(client):
    """MEMBER não pode atribuir cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_massign1", "cr_massign2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "X",
        "color": "#000000",
    })
    role_id = resp.json()["id"]

    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers2,
        json={"role_id": role_id},
    )
    assert resp.status_code == 403


# ------------------------------------------------------------------
# Múltiplos cargos por membro
# ------------------------------------------------------------------


async def test_assign_multiple_roles_to_member(client):
    """Membro pode ter vários cargos simultaneamente."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_multi1", "cr_multi2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    # Criar 3 cargos
    role_ids = []
    for name, color in [("Dev", "#3B82F6"), ("Mod", "#10B981"), ("Vet", "#F59E0B")]:
        resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
            "name": name, "color": color,
        })
        role_ids.append(resp.json()["id"])

    # Atribuir os 3
    for rid in role_ids:
        resp = await client.post(
            f"/groups/{group_id}/members/{user2_id}/roles",
            headers=headers1,
            json={"role_id": rid},
        )
        assert resp.status_code == 201

    # Verificar que tem 3 cargos
    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    assert resp.status_code == 200
    roles = resp.json()
    assert len(roles) == 3


async def test_remove_only_one_role(client):
    """Remover apenas um cargo mantém os outros."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_rmone1", "cr_rmone2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    role_ids = []
    for name in ["A", "B"]:
        resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
            "name": name, "color": "#3B82F6",
        })
        role_ids.append(resp.json()["id"])

    for rid in role_ids:
        await client.post(
            f"/groups/{group_id}/members/{user2_id}/roles",
            headers=headers1,
            json={"role_id": rid},
        )

    # Remover apenas o primeiro
    resp = await client.delete(
        f"/groups/{group_id}/members/{user2_id}/roles/{role_ids[0]}",
        headers=headers1,
    )
    assert resp.status_code == 200
    remaining = resp.json()["roles"]
    assert len(remaining) == 1
    assert remaining[0]["id"] == role_ids[1]


async def test_remove_all_roles(client):
    """Remover todos os cargos de um membro."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_rmall1", "cr_rmall2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    for name in ["A", "B"]:
        resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
            "name": name, "color": "#3B82F6",
        })
        rid = resp.json()["id"]
        await client.post(
            f"/groups/{group_id}/members/{user2_id}/roles",
            headers=headers1,
            json={"role_id": rid},
        )

    # Remover um por um
    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    for role in resp.json():
        await client.delete(
            f"/groups/{group_id}/members/{user2_id}/roles/{role['id']}",
            headers=headers1,
        )

    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    assert resp.json() == []


async def test_prevent_duplicate_assignment(client):
    """Não é possível atribuir o mesmo cargo duas vezes."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_dup1", "cr_dup2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "X", "color": "#000000",
    })
    role_id = resp.json()["id"]

    # Primeira atribuição
    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )
    assert resp.status_code == 201

    # Segunda atribuição (duplicata)
    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )
    assert resp.status_code == 400


async def test_roles_ordered_by_order_field(client):
    """Cargos são exibidos respeitando o campo order."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_order1", "cr_order2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    # Criar cargos com orders diferentes
    for name, order in [("Veterano", 3), ("Moderador", 1), ("Dev", 2)]:
        resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
            "name": name, "color": "#3B82F6", "order": order,
        })
        rid = resp.json()["id"]
        await client.post(
            f"/groups/{group_id}/members/{user2_id}/roles",
            headers=headers1,
            json={"role_id": rid},
        )

    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    roles = resp.json()
    assert len(roles) == 3
    # Deve estar ordenado: Moderador(1), Dev(2), Veterano(3)
    assert roles[0]["name"] == "Moderador"
    assert roles[1]["name"] == "Dev"
    assert roles[2]["name"] == "Veterano"


# ------------------------------------------------------------------
# Isolamento entre grupos
# ------------------------------------------------------------------


async def test_cannot_assign_role_from_other_group(client):
    """Não é possível atribuir cargo de outro grupo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_cross1", "cr_cross2")
    group_a = await _create_group(client, headers1, "Grupo A")
    group_b = await _create_group(client, headers1, "Grupo B")
    await _add_member(client, headers1, group_a, user2_id)
    await _add_member(client, headers1, group_b, user2_id)

    # Criar cargo no grupo A
    resp = await client.post(f"/groups/{group_a}/roles", headers=headers1, json={
        "name": "CargoA",
        "color": "#3B82F6",
    })
    role_a_id = resp.json()["id"]

    # Tentar atribuir cargo do grupo A a membro do grupo B
    resp = await client.post(
        f"/groups/{group_b}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_a_id},
    )
    assert resp.status_code == 400, f"Should not assign cross-group role: {resp.text}"


async def test_roles_are_independent_between_groups(client):
    """Cargos de grupos diferentes são independentes."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_indep1", "cr_indep2")
    group_a = await _create_group(client, headers1, "Grupo A")
    group_b = await _create_group(client, headers1, "Grupo B")

    # Criar cargos diferentes em cada grupo
    resp_a = await client.post(f"/groups/{group_a}/roles", headers=headers1, json={
        "name": "Dev",
        "color": "#3B82F6",
    })
    resp_b = await client.post(f"/groups/{group_b}/roles", headers=headers1, json={
        "name": "Moderador",
        "color": "#10B981",
    })

    # Listar cargos do grupo A
    resp = await client.get(f"/groups/{group_a}/roles", headers=headers1)
    roles_a = resp.json()
    assert len(roles_a) == 1
    assert roles_a[0]["name"] == "Dev"

    # Listar cargos do grupo B
    resp = await client.get(f"/groups/{group_b}/roles", headers=headers1)
    roles_b = resp.json()
    assert len(roles_b) == 1
    assert roles_b[0]["name"] == "Moderador"


# ------------------------------------------------------------------
# Cargos não alteram papéis administrativos
# ------------------------------------------------------------------


async def test_custom_role_does_not_change_admin_role(client):
    """Cargo personalizado não altera OWNER/ADMIN/MEMBER."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_nochange1", "cr_nochange2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "FakeAdmin",
        "color": "#EF4444",
    })
    role_id = resp.json()["id"]

    # Atribuir cargo ao user2 (que é MEMBER)
    resp = await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )
    assert resp.status_code == 201
    member_data = resp.json()
    assert member_data["role"] == "MEMBER", "Custom role should not change admin role"
    assert len(member_data["roles"]) == 1
    assert member_data["roles"][0]["id"] == role_id

    # Verificar que user2 ainda não pode criar cargos
    resp = await client.post(f"/groups/{group_id}/roles", headers=headers2, json={
        "name": "ShouldFail",
        "color": "#000000",
    })
    assert resp.status_code == 403


# ------------------------------------------------------------------
# Consulta de cargo no contexto do grupo
# ------------------------------------------------------------------


async def test_get_member_role_in_group(client):
    """Consultar cargo de membro dentro do grupo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_getrole1", "cr_getrole2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Especialista",
        "color": "#8B5CF6",
    })
    role_id = resp.json()["id"]

    await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )

    # Consultar cargos do user2 no grupo
    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    assert resp.status_code == 200
    roles_data = resp.json()
    assert len(roles_data) == 1
    assert roles_data[0]["name"] == "Especialista"


async def test_get_member_roles_returns_empty_when_no_role(client):
    """Consultar cargos retorna lista vazia quando não há cargo."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_nullrole1", "cr_nullrole2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    assert resp.status_code == 200
    assert resp.json() == []


# ------------------------------------------------------------------
# Persistência
# ------------------------------------------------------------------


async def test_role_persists_after_new_session(client):
    """Cargo persiste após nova sessão (mesmo client, nova request)."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_persist1", "cr_persist2")
    group_id = await _create_group(client, headers1)
    await _add_member(client, headers1, group_id, user2_id)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "Persistente",
        "color": "#10B981",
    })
    role_id = resp.json()["id"]

    await client.post(
        f"/groups/{group_id}/members/{user2_id}/roles",
        headers=headers1,
        json={"role_id": role_id},
    )

    # Nova request (simula nova sessão)
    resp = await client.get(f"/groups/{group_id}/members", headers=headers1)
    members = resp.json()
    user2_member = [m for m in members if m["user_id"] == user2_id][0]
    assert len(user2_member["roles"]) == 1
    assert user2_member["roles"][0]["id"] == role_id

    # Verificar cargo
    resp = await client.get(f"/groups/{group_id}/members/{user2_id}/roles", headers=headers1)
    assert resp.json()[0]["name"] == "Persistente"


# ------------------------------------------------------------------
# Validações
# ------------------------------------------------------------------


async def test_create_role_invalid_color(client):
    """Cor inválida é rejeitada."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_badcolor1", "cr_badcolor2")
    group_id = await _create_group(client, headers1)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "X",
        "color": "red",
    })
    assert resp.status_code == 422


async def test_create_role_empty_name(client):
    """Nome vazio é rejeitado."""
    headers1, user1_id, headers2, user2_id = await _make_friends(client, "cr_emptyname1", "cr_emptyname2")
    group_id = await _create_group(client, headers1)

    resp = await client.post(f"/groups/{group_id}/roles", headers=headers1, json={
        "name": "",
        "color": "#000000",
    })
    assert resp.status_code == 422