"""Privacidade da listagem pública de usuários (V2-1)."""

from tests.conftest import unique_email, unique_username

PUBLIC_FIELDS = {
    "id",
    "username",
    "display_name",
    "avatar_url",
    "bio",
    "frame_id",
    "profile_color",
}


async def _register_and_login(client, prefix):
    email = unique_email(prefix)
    username = unique_username(prefix)
    response = await client.post(
        "/users/register",
        json={"username": username, "email": email, "password": "Str0ng!Pass"},
    )
    assert response.status_code == 201, response.text
    response = await client.post(
        "/users/login", data={"username": email, "password": "Str0ng!Pass"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}, email, username


async def test_list_users_exposes_only_public_fields(client):
    headers, email, username = await _register_and_login(client, "privacy_a")
    await _register_and_login(client, "privacy_b")

    response = await client.get("/users", headers=headers)
    assert response.status_code == 200, response.text

    users = response.json()
    assert len(users) >= 2
    for user in users:
        assert set(user.keys()) == PUBLIC_FIELDS

    listed = next(u for u in users if u["username"] == username)
    assert "email" not in listed
    assert "is_admin" not in listed
    assert email not in str(users)


async def test_own_profile_still_returns_email(client):
    headers, email, _ = await _register_and_login(client, "privacy_me")

    response = await client.get("/users/me-profile", headers=headers)

    assert response.status_code == 200
    assert response.json()["email"] == email


async def test_list_users_requires_authentication(client):
    response = await client.get("/users")
    assert response.status_code == 401
