"""V2-5: conflito de cadastro não deve revelar qual campo já existe."""

from tests.conftest import unique_email, unique_username


async def test_registration_conflict_is_generic_for_email_and_username(client):
    email = unique_email("conflict")
    username = unique_username("conflict")
    payload = {"username": username, "email": email, "password": "Str0ng!Pass"}

    created = await client.post("/users/register", json=payload)
    assert created.status_code == 201, created.text

    same_email = await client.post(
        "/users/register",
        json={
            "username": unique_username("conflict"),
            "email": email,
            "password": "Str0ng!Pass",
        },
    )
    same_username = await client.post(
        "/users/register",
        json={
            "username": username,
            "email": unique_email("conflict"),
            "password": "Str0ng!Pass",
        },
    )

    assert same_email.status_code == 409
    assert same_username.status_code == 409

    detail_email = same_email.json()["detail"]
    detail_username = same_username.json()["detail"]
    assert detail_email == detail_username
    assert email not in detail_email
    assert username not in detail_username
    assert "e-mail" not in detail_email.lower()
    assert "usuário" not in detail_email.lower()

    # O usuário original continua íntegro e único.
    login = await client.post(
        "/users/login", data={"username": email, "password": "Str0ng!Pass"}
    )
    assert login.status_code == 200
