"""Testes do armazenamento de uploads (B2 via S3) e do roteador de mídia."""

import io
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from app.core.config import Settings
from app.services import storage
from tests.conftest import unique_email, unique_username


class FakeS3:
    """Cliente S3 falso em memória (mesma superfície usada pela aplicação)."""

    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[(Bucket, Key)] = bytes(Body)

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise Exception("404 NoSuchKey")
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def generate_presigned_url(self, operation, Params=None, ExpiresIn=None):
        return (
            f"https://fake-b2.example/{Params['Bucket']}/{Params['Key']}"
            f"?expires={ExpiresIn}"
        )


@pytest.fixture
def fake_b2(monkeypatch, tmp_path):
    fake = FakeS3()
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "_get_client", lambda: fake)
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "uploads")
    storage.reset_client()
    return fake


@pytest.fixture
def local_only(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "is_configured", lambda: False)
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "uploads")
    return tmp_path / "uploads"


def _png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), (10, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


async def _auth_headers(client, prefix="b2user"):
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
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_upload_avatar_stores_object_in_b2(client, fake_b2):
    headers = await _auth_headers(client)

    response = await client.post(
        "/profile/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200, response.text
    url = response.json()["avatar_url"]
    assert url.startswith("/uploads/avatars/")

    key = url.removeprefix("/uploads/")
    assert (storage.settings.B2_BUCKET_NAME, key) in fake_b2.objects

    profile = await client.get("/profile/me", headers=headers)
    assert profile.json()["avatar_url"] == url


async def test_upload_banner_stores_object_in_b2(client, fake_b2):
    headers = await _auth_headers(client)

    response = await client.post(
        "/profile/me/banner",
        headers=headers,
        files={"file": ("banner.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200, response.text
    url = response.json()["banner_url"]
    assert url.startswith("/uploads/banners/")
    key = url.removeprefix("/uploads/")
    assert (storage.settings.B2_BUCKET_NAME, key) in fake_b2.objects


async def test_media_route_redirects_to_signed_url(client, fake_b2):
    fake_b2.objects[(storage.settings.B2_BUCKET_NAME, "avatars/legacy.png")] = _png_bytes()

    response = await client.get("/uploads/avatars/legacy.png")

    assert response.status_code == 307
    assert response.headers["location"].startswith("https://fake-b2.example/")
    assert "avatars/legacy.png" in response.headers["location"]


async def test_media_route_404_when_object_missing(client, fake_b2):
    response = await client.get("/uploads/avatars/nao-existe.png")
    assert response.status_code == 404


async def test_remove_avatar_deletes_object_and_clears_profile(client, fake_b2):
    headers = await _auth_headers(client)
    uploaded = await client.post(
        "/profile/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    url = uploaded.json()["avatar_url"]
    key = url.removeprefix("/uploads/")

    response = await client.delete("/profile/me/avatar", headers=headers)

    assert response.status_code == 204
    assert (storage.settings.B2_BUCKET_NAME, key) not in fake_b2.objects
    profile = await client.get("/profile/me", headers=headers)
    assert profile.json()["avatar_url"] is None


async def test_existing_user_paths_remain_compatible(client, fake_b2):
    # Caminho antigo já gravado no banco continua resolvendo pela mesma URL.
    key = "banners/antigo.png"
    fake_b2.objects[(storage.settings.B2_BUCKET_NAME, key)] = _png_bytes()

    response = await client.get(f"/uploads/{key}")

    assert response.status_code == 307
    assert key in response.headers["location"]


async def test_image_survives_restart(client, fake_b2):
    headers = await _auth_headers(client)
    uploaded = await client.post(
        "/profile/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    url = uploaded.json()["avatar_url"]

    # Simula reinício: cliente em cache descartado e disco local vazio.
    storage.reset_client()
    if storage.LOCAL_ROOT.exists():
        assert not any(storage.LOCAL_ROOT.rglob("*"))

    response = await client.get(url)
    assert response.status_code == 307


async def test_upload_requires_authentication(client):
    response = await client.post(
        "/profile/me/avatar",
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 401

    response = await client.delete("/profile/me/avatar")
    assert response.status_code == 401


async def test_local_fallback_without_b2(client, local_only):
    headers = await _auth_headers(client)
    uploaded = await client.post(
        "/profile/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    url = uploaded.json()["avatar_url"]

    local = local_only / url.removeprefix("/uploads/")
    assert local.is_file()

    response = await client.get(url)
    assert response.status_code == 200
    assert response.content == _png_bytes()


def test_key_mapping_rejects_traversal():
    assert storage.key_from_url("/uploads/avatars/x.png") == "avatars/x.png"
    assert storage.key_from_url("uploads/avatars/x.png") == "avatars/x.png"
    assert storage.key_from_url("/uploads/../../etc/passwd") is None
    assert storage.key_from_url("") is None


def test_partial_b2_configuration_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, B2_KEY_ID="chave-sem-o-resto")
