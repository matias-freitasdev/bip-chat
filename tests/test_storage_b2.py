"""Testes do armazenamento de uploads (B2 via S3) e do roteador de mídia."""

import io
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from app.core.config import Settings
from app.services import storage
from tests.conftest import unique_email, unique_username


class FakeNotFound(Exception):
    """Imita o ClientError do botocore para objeto ausente."""

    def __init__(self):
        self.response = {"Error": {"Code": "NoSuchKey"}}


class FakeS3:
    """Cliente S3 falso em memória (mesma superfície usada pela aplicação)."""

    def __init__(self):
        self.objects = {}
        self.put_calls = []
        self.head_calls = 0
        self.fail_head = False
        self.fail_presign = False

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, "kwargs": kwargs})
        self.objects[(Bucket, Key)] = bytes(Body)

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket, Key):
        self.head_calls += 1
        if self.fail_head:
            raise RuntimeError("B2 indisponível")
        if (Bucket, Key) not in self.objects:
            raise FakeNotFound()
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def generate_presigned_url(self, operation, Params=None, ExpiresIn=None):
        if self.fail_presign:
            raise RuntimeError("falha ao assinar")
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
    assert fake_b2.head_calls == 0, "a rota de mídia não deve fazer HEAD"


async def test_media_route_redirects_even_when_object_missing(client, fake_b2):
    # A existência é decidida pelo próprio B2 no GET; a rota não faz HEAD.
    response = await client.get("/uploads/avatars/nao-existe.png")

    assert response.status_code == 307
    assert response.headers["location"].startswith("https://fake-b2.example/")
    assert fake_b2.head_calls == 0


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


def test_b2_environment_variable_names(monkeypatch):
    """Os nomes usados no Render devem ser lidos exatamente assim."""
    monkeypatch.setenv("B2_KEY_ID", "key-id")
    monkeypatch.setenv("B2_APPLICATION_KEY", "app-key")
    monkeypatch.setenv("B2_BUCKET_NAME", "bip-chat")
    monkeypatch.setenv("B2_S3_ENDPOINT", "https://s3.us-east-005.backblazeb2.com")
    monkeypatch.setenv("B2_REGION", "us-east-005")

    settings = Settings(_env_file=None)

    assert settings.B2_KEY_ID == "key-id"
    assert settings.B2_APPLICATION_KEY == "app-key"
    assert settings.B2_BUCKET_NAME == "bip-chat"
    assert settings.B2_S3_ENDPOINT == "https://s3.us-east-005.backblazeb2.com"
    assert settings.B2_REGION == "us-east-005"


async def test_upload_sets_immutable_cache_control(client, fake_b2):
    headers = await _auth_headers(client)
    await client.post(
        "/profile/me/avatar",
        headers=headers,
        files={"file": ("avatar.png", _png_bytes(), "image/png")},
    )
    cache_control = fake_b2.put_calls[-1]["kwargs"].get("CacheControl", "")
    assert cache_control.startswith("private,")


async def test_media_route_does_not_call_head_object(client, fake_b2):
    # Mesmo que o HEAD viesse a falhar, ele não é chamado pela rota.
    fake_b2.fail_head = True
    response = await client.get("/uploads/avatars/qualquer.png")

    assert response.status_code == 307
    assert fake_b2.head_calls == 0


async def test_media_route_returns_503_when_presign_fails(client, fake_b2):
    fake_b2.fail_presign = True
    response = await client.get("/uploads/avatars/qualquer.png")

    # Falha ao assinar não é "arquivo ausente".
    assert response.status_code == 503


async def test_backfill_does_not_duplicate_concurrent_uploads(fake_b2):
    import asyncio

    target = storage.LOCAL_ROOT / "avatars" / "legacy.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(_png_bytes())
    url = "/uploads/avatars/legacy.png"

    await asyncio.gather(
        storage.backfill_local(url),
        storage.backfill_local(url),
    )

    puts = [call for call in fake_b2.put_calls if call["Key"] == "avatars/legacy.png"]
    assert len(puts) == 1
    assert (storage.settings.B2_BUCKET_NAME, "avatars/legacy.png") in fake_b2.objects
    # O backfill continua usando HEAD para não sobrescrever objetos.
    assert fake_b2.head_calls >= 1


async def test_group_image_filenames_are_unique(local_only):
    import uuid
    from io import BytesIO

    from starlette.datastructures import UploadFile

    from app.utils.upload import save_group_image

    group_id = uuid.uuid4()
    first = await save_group_image(
        UploadFile(file=BytesIO(_png_bytes()), filename="g.png"), group_id
    )
    second = await save_group_image(
        UploadFile(file=BytesIO(_png_bytes()), filename="g.png"), group_id
    )

    assert first != second
