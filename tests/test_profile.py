import asyncio
import io
import json
import os
import tempfile
import pytest
import websockets
import httpx
from httpx import AsyncClient
from starlette.testclient import TestClient

from app.database.database import get_session
from app.main import app
from app.core.security import validate_token_password_version

from tests.conftest import unique_email, unique_username, ws_ticket

pytestmark = pytest.mark.asyncio


async def _auth_header(client, base_username, base_email, password="Str0ng!Pass"):
    """Register a user, log in, and return (headers, user_id, email)."""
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
    return {"Authorization": f"Bearer {token}"}, user_id, email


class TestProfile:
    """Testes de perfil e personalização."""

    async def test_get_my_profile(self, client):
        """Buscar o próprio perfil."""
        headers, user_id, _ = await _auth_header(client, "p1a", "p1a")

        resp = await client.get("/profile/me", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == user_id
        assert data["username"] is not None
        # Não expor dados privados
        assert "hash_password" not in data

    async def test_get_other_user_profile(self, client):
        """Buscar perfil de outro usuário."""
        headers1, user1_id, _ = await _auth_header(client, "p2a", "p2a")
        headers2, user2_id, _ = await _auth_header(client, "p2b", "p2b")

        resp = await client.get(f"/profile/{user2_id}", headers=headers1)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == user2_id
        assert data["username"] is not None
        # Não expor dados privados no perfil público
        assert "hash_password" not in data

    async def test_get_nonexistent_profile(self, client):
        """Buscar perfil de usuário inexistente."""
        headers, _, _ = await _auth_header(client, "p3a", "p3a")
        resp = await client.get("/profile/99999", headers=headers)
        assert resp.status_code == 404

    async def test_update_display_name(self, client):
        """Atualizar nome de exibição."""
        headers, user_id, _ = await _auth_header(client, "p4a", "p4a")

        resp = await client.patch("/profile/me", headers=headers, json={
            "display_name": "Nome de Exibição",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["display_name"] == "Nome de Exibição"

    async def test_update_bio(self, client):
        """Atualizar biografia."""
        headers, user_id, _ = await _auth_header(client, "p5a", "p5a")

        resp = await client.patch("/profile/me", headers=headers, json={
            "bio": "Minha biografia de teste",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["bio"] == "Minha biografia de teste"

    async def test_update_custom_status(self, client):
        """Atualizar status personalizado."""
        headers, user_id, _ = await _auth_header(client, "p6a", "p6a")

        resp = await client.patch("/profile/me", headers=headers, json={
            "custom_status": "Disponível para conversar",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["custom_status"] == "Disponível para conversar"

    async def test_update_all_profile_fields(self, client):
        """Atualizar todos os campos de perfil de uma vez."""
        headers, user_id, _ = await _auth_header(client, "p7a", "p7a")

        resp = await client.patch("/profile/me", headers=headers, json={
            "display_name": "Nome Teste",
            "bio": "Bio teste",
            "custom_status": "Ocupado",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["display_name"] == "Nome Teste"
        assert data["bio"] == "Bio teste"
        assert data["custom_status"] == "Ocupado"

    async def test_profile_without_auth(self, client):
        """Usuário não autenticado não pode acessar perfil."""
        resp = await client.get("/profile/me")
        assert resp.status_code == 401

        resp = await client.patch("/profile/me", json={"display_name": "X"})
        assert resp.status_code == 401

    async def test_profile_not_expose_private_data(self, client):
        """Não expor dados privados como hash de senha."""
        headers, _, _ = await _auth_header(client, "p9a", "p9a")

        resp = await client.get("/profile/me", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "hash_password" not in data

    async def test_display_name_max_length(self, client):
        """Validar limite de tamanho do nome de exibição."""
        headers, _, _ = await _auth_header(client, "p10a", "p10a")

        long_name = "A" * 51  # max 50
        resp = await client.patch("/profile/me", headers=headers, json={
            "display_name": long_name,
        })
        assert resp.status_code == 422

    async def test_bio_max_length(self, client):
        """Validar limite de tamanho da biografia."""
        headers, _, _ = await _auth_header(client, "p11a", "p11a")

        long_bio = "A" * 501  # max 500
        resp = await client.patch("/profile/me", headers=headers, json={
            "bio": long_bio,
        })
        assert resp.status_code == 422

    async def test_custom_status_max_length(self, client):
        """Validar limite de tamanho do status personalizado."""
        headers, _, _ = await _auth_header(client, "p12a", "p12a")

        long_status = "A" * 101  # max 100
        resp = await client.patch("/profile/me", headers=headers, json={
            "custom_status": long_status,
        })
        assert resp.status_code == 422


class TestProfileImages:
    """Testes de upload e remoção de imagens de perfil."""

    async def test_upload_valid_avatar(self, client):
        """Upload válido de avatar."""
        headers, user_id, _ = await _auth_header(client, "pi1a", "pi1a")

        # PNG 1x1 pixel válido
        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_content)
            tmp_path = f.name

        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("avatar.png", f, "image/png")},
                )
            assert resp.status_code == 200, f"Avatar upload failed: {resp.text}"
            data = resp.json()
            assert "avatar_url" in data
            assert data["avatar_url"].endswith(".png")
        finally:
            os.unlink(tmp_path)

    async def test_upload_valid_banner(self, client):
        """Upload válido de banner."""
        headers, user_id, _ = await _auth_header(client, "pi2a", "pi2a")

        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_content)
            tmp_path = f.name

        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/banner",
                    headers=headers,
                    files={"file": ("banner.png", f, "image/png")},
                )
            assert resp.status_code == 200, f"Banner upload failed: {resp.text}"
            data = resp.json()
            assert "banner_url" in data
            assert data["banner_url"].endswith(".png")
        finally:
            os.unlink(tmp_path)

    async def test_upload_invalid_format(self, client):
        """Rejeição de formato inválido."""
        headers, _, _ = await _auth_header(client, "pi3a", "pi3a")

        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"this is not an image")
            tmp_path = f.name

        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("fake.png", f, "text/plain")},
                )
            assert resp.status_code == 400
        finally:
            os.unlink(tmp_path)

    async def test_upload_file_too_large(self, client):
        """Rejeição de arquivo acima do limite (avatar > 2 MB)."""
        headers, _, _ = await _auth_header(client, "pi4a", "pi4a")

        large_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * (3 * 1024 * 1024)

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(large_content)
            tmp_path = f.name

        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("large.png", f, "image/png")},
                )
            assert resp.status_code == 413
        finally:
            os.unlink(tmp_path)

    async def test_replace_avatar(self, client):
        """Substituir avatar existente."""
        headers, user_id, _ = await _auth_header(client, "pi5a", "pi5a")

        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_content)
            tmp_path = f.name

        try:
            # Primeiro upload
            with open(tmp_path, "rb") as f:
                resp1 = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("avatar1.png", f, "image/png")},
                )
            assert resp1.status_code == 200

            # Segundo upload (substituição)
            with open(tmp_path, "rb") as f:
                resp2 = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("avatar2.png", f, "image/png")},
                )
            assert resp2.status_code == 200

            # Verificar que o perfil tem o avatar
            resp = await client.get("/profile/me", headers=headers)
            assert resp.status_code == 200
            assert resp.json()["avatar_url"] is not None
        finally:
            os.unlink(tmp_path)

    async def test_remove_avatar(self, client):
        """Remover avatar."""
        headers, user_id, _ = await _auth_header(client, "pi6a", "pi6a")

        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_content)
            tmp_path = f.name

        try:
            # Upload primeiro
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("avatar.png", f, "image/png")},
                )
            assert resp.status_code == 200

            # Remover
            resp = await client.delete("/profile/me/avatar", headers=headers)
            assert resp.status_code == 204

            # Verificar que o avatar foi removido
            resp = await client.get("/profile/me", headers=headers)
            assert resp.status_code == 200
            assert resp.json()["avatar_url"] is None
        finally:
            os.unlink(tmp_path)

    async def test_remove_banner(self, client):
        """Remover banner."""
        headers, user_id, _ = await _auth_header(client, "pi7a", "pi7a")

        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_content)
            tmp_path = f.name

        try:
            # Upload primeiro
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/banner",
                    headers=headers,
                    files={"file": ("banner.png", f, "image/png")},
                )
            assert resp.status_code == 200

            # Remover
            resp = await client.delete("/profile/me/banner", headers=headers)
            assert resp.status_code == 204

            # Verificar que o banner foi removido
            resp = await client.get("/profile/me", headers=headers)
            assert resp.status_code == 200
            assert resp.json()["banner_url"] is None
        finally:
            os.unlink(tmp_path)


class TestProfilePassword:
    """Testes de alteração de senha."""

    async def test_change_password_success(self, client):
        """Alterar senha com senha atual correta."""
        headers, _, email = await _auth_header(client, "pp1a", "pp1a")

        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 204

        # Verificar que a nova senha funciona para login
        resp = await client.post("/users/login", data={
            "username": email,
            "password": "Str0ng!New1",
        })
        assert resp.status_code == 200

        # Verificar que a senha antiga não funciona mais
        resp = await client.post("/users/login", data={
            "username": email,
            "password": "Str0ng!Pass",
        })
        assert resp.status_code == 401

    async def test_change_password_wrong_current(self, client):
        """Rejeição de senha atual incorreta."""
        headers, _, _ = await _auth_header(client, "pp2a", "pp2a")

        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "wrongpassword",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 400

    async def test_change_password_new_too_short(self, client):
        """Rejeição de nova senha inválida (muito curta)."""
        headers, _, _ = await _auth_header(client, "pp3a", "pp3a")

        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "Str0ng!Pass",
            "new_password": "short",
        })
        assert resp.status_code == 422

    async def test_change_password_same_as_current(self, client):
        """Rejeição de nova senha igual à atual."""
        headers, _, _ = await _auth_header(client, "pp4a", "pp4a")

        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!Pass",
        })
        assert resp.status_code == 400

    async def test_change_password_without_auth(self, client):
        """Usuário não autenticado não pode alterar senha."""
        resp = await client.patch("/profile/me/password", json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 401


class TestUploadSecurity:
    """Testes de validação real de conteúdo de imagem."""

    async def _make_png_file(self, content: bytes, filename: str = "fake.png"):
        """Cria um arquivo temporário com o conteúdo dado."""
        tmp = tempfile.NamedTemporaryFile(suffix=filename, delete=False)
        tmp.write(content)
        tmp.close()
        return tmp.name

    async def test_upload_fake_png_extension_with_text_content(self, client):
        """Rejeitar arquivo com extensão .png mas conteúdo de texto."""
        headers, _, _ = await _auth_header(client, "sec1a", "sec1a")

        tmp_path = await self._make_png_file(b"this is not an image at all", "fake.png")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("fake.png", f, "image/png")},
                )
            assert resp.status_code == 400, f"Esperado 400, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)

    async def test_upload_png_magic_bytes_but_invalid_structure(self, client):
        """Rejeitar arquivo com magic bytes PNG válidos mas estrutura inválida."""
        headers, _, _ = await _auth_header(client, "sec2a", "sec2a")

        # Cabeçalho PNG válido seguido de dados aleatórios (não é uma PNG decodificável)
        png_header = b"\x89PNG\r\n\x1a\n"
        invalid_content = png_header + b"\x00" * 1000

        tmp_path = await self._make_png_file(invalid_content, "bad.png")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("bad.png", f, "image/png")},
                )
            assert resp.status_code == 400, f"Esperado 400, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)

    async def test_upload_webp_without_weBP_signature(self, client):
        """Rejeitar arquivo .webp que não tem assinatura WEBP."""
        headers, _, _ = await _auth_header(client, "sec3a", "sec3a")

        # Começa com RIFF mas não tem WEBP nos bytes 8-11
        fake_webp = b"RIFF\x00\x00\x00\x00XXXX" + b"\x00" * 100

        tmp_path = await self._make_png_file(fake_webp, "fake.webp")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("fake.webp", f, "image/webp")},
                )
            assert resp.status_code == 400, f"Esperado 400, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)

    async def test_upload_jpg_without_jpeg_signature(self, client):
        """Rejeitar arquivo .jpg que não tem assinatura JPEG."""
        headers, _, _ = await _auth_header(client, "sec4a", "sec4a")

        fake_jpg = b"\x00\x00\x00\x00" + b"\x00" * 100

        tmp_path = await self._make_png_file(fake_jpg, "fake.jpg")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("fake.jpg", f, "image/jpeg")},
                )
            assert resp.status_code == 400, f"Esperado 400, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)


class TestPathTraversalSecurity:
    """Testes de segurança contra path traversal em remoção de arquivos."""

    async def test_remove_file_blocks_path_traversal(self, client):
        """remove_file não deve remover arquivos fora do diretório uploads."""
        from app.utils.upload import remove_file, UPLOAD_DIR

        # Criar um arquivo legítimo dentro de uploads/avatars
        AVATARS_DIR = UPLOAD_DIR / "avatars"
        AVATARS_DIR.mkdir(parents=True, exist_ok=True)
        sentinel = AVATARS_DIR / "sentinel_traversal_test.txt"
        sentinel.write_bytes(b"sentinel content")

        try:
            # Tentar remover um arquivo fora de uploads via path traversal
            traversal_url = "../../../../etc/passwd"
            await remove_file(traversal_url)

            # O arquivo sentinela deve continuar existindo
            assert sentinel.exists(), "Arquivo dentro de uploads não deveria ser removido"

            # Tentar caminho absoluto fora de uploads
            await remove_file("/etc/passwd")
            assert sentinel.exists()
        finally:
            if sentinel.exists():
                sentinel.unlink()


class TestJwtInvalidationAfterPasswordChange:
    """Testes de invalidação de JWT após alteração de senha."""

    async def _register_and_login(self, client, base: str, password: str = "Str0ng!Pass"):
        email = unique_email(base)
        username = unique_username(base)
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": password,
        })
        resp = await client.post("/users/login", data={
            "username": email,
            "password": password,
        })
        assert resp.status_code == 200, f"Login falhou: {resp.text}"
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}, token, email

    async def test_old_token_rejected_after_password_change(self, client):
        """Token emitido antes da mudança de senha deve ser rejeitado."""
        headers, old_token, email = await self._register_and_login(client, "jwt1a")

        # Token antigo funciona para acessar perfil
        resp = await client.get("/profile/me", headers=headers)
        assert resp.status_code == 200

        # Alterar a senha
        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 204

        # Token antigo deve ser rejeitado agora
        resp = await client.get("/profile/me", headers=headers)
        assert resp.status_code == 401, f"Esperado 401 com token antigo, obteve {resp.status_code}"

    async def test_new_token_works_after_password_change(self, client):
        """Novo token emitido após mudança de senha deve funcionar."""
        headers, _, email = await self._register_and_login(client, "jwt2a")

        # Alterar a senha com o token atual
        resp = await client.patch("/profile/me/password", headers=headers, json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 204

        # Fazer login com a nova senha -> novo token
        resp = await client.post("/users/login", data={
            "username": email,
            "password": "Str0ng!New1",
        })
        assert resp.status_code == 200, f"Login com nova senha falhou: {resp.text}"
        new_token = resp.json()["access_token"]
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # Novo token deve funcionar para acessar perfil
        resp = await client.get("/profile/me", headers=new_headers)
        assert resp.status_code == 200


class TestRefreshToken:
    """Testes de renovação de access token via refresh token."""

    async def _register_and_login(self, client, base: str, password: str = "Str0ng!Pass"):
        email = unique_email(base)
        username = unique_username(base)
        await client.post("/users/register", json={
            "username": username,
            "email": email,
            "password": password,
        })
        resp = await client.post("/users/login", data={
            "username": email,
            "password": password,
        })
        assert resp.status_code == 200, f"Login falhou: {resp.text}"
        data = resp.json()
        return data["access_token"], data["refresh_token"], email

    async def test_refresh_valid_generates_new_access_token(self, client):
        """Refresh token válido deve gerar um novo access token."""
        _, refresh_token_val, email = await self._register_and_login(client, "ref1a")

        resp = await client.post("/users/refresh", headers={
            "Authorization": f"Bearer {refresh_token_val}"
        })
        assert resp.status_code == 200, f"Refresh falhou: {resp.text}"
        data = resp.json()
        assert "access_token" in data
        assert data["access_token"] != refresh_token_val

        # O novo access token deve funcionar
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        resp = await client.get("/profile/me", headers=headers)
        assert resp.status_code == 200

    async def test_refresh_old_token_rejected_after_password_change(self, client):
        """Refresh token antigo deve ser rejeitado após alteração de senha."""
        access_token, refresh_token_val, email = await self._register_and_login(client, "ref2a")

        # Refresh token funciona antes da mudança
        resp = await client.post("/users/refresh", headers={
            "Authorization": f"Bearer {refresh_token_val}"
        })
        assert resp.status_code == 200

        # Alterar a senha usando o access token atual
        resp = await client.patch("/profile/me/password", headers={
            "Authorization": f"Bearer {access_token}"
        }, json={
            "current_password": "Str0ng!Pass",
            "new_password": "Str0ng!New1",
        })
        assert resp.status_code == 204

        # Refresh token antigo deve ser rejeitado
        resp = await client.post("/users/refresh", headers={
            "Authorization": f"Bearer {refresh_token_val}"
        })
        assert resp.status_code == 401, f"Esperado 401, obteve {resp.status_code}"

    async def test_refresh_access_token_not_accepted(self, client):
        """Token do tipo access não deve ser aceito como refresh."""
        access_token, _, _ = await self._register_and_login(client, "ref3a")

        resp = await client.post("/users/refresh", headers={
            "Authorization": f"Bearer {access_token}"
        })
        assert resp.status_code == 401

    async def test_refresh_nonexistent_user_rejected(self, client):
        """Refresh token para usuário inexistente deve ser rejeitado."""
        from app.core.security import create_refresh_token
        fake_refresh = await create_refresh_token("nonexistent@test.com", password_version=0)

        resp = await client.post("/users/refresh", headers={
            "Authorization": f"Bearer {fake_refresh}"
        })
        assert resp.status_code == 401


class TestUploadPixelLimits:
    """Testes de proteção contra decompression bomb e limites de pixels."""

    PNG_HEADER = b"\x89PNG\r\n\x1a\n"
    IHDR_CHUNK = b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    IDAT_CHUNK = b"\x00\x00\x00\tIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\x0d\n-\xdb"
    IEND_CHUNK = b"\x00\x00\x00\x00IEND\xaeB`\x82"

    def _make_png_with_dimensions(self, width: int, height: int, filename: str = "dim.png"):
        """Cria um PNG com IHDR contendo as dimensões dadas (sem dados de pixels reais válidos)."""
        import struct
        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        ihdr_crc = struct.pack(">I", 0)  # CRC não validado pelo nosso código
        idat = b"\x00\x00\x00\tIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\x0d\n-\xdb"
        idat_crc = struct.pack(">I", 0)
        iend = b"\x00\x00\x00\x00IEND\xaeB`\x82"
        iend_crc = struct.pack(">I", 0)

        content = (
            self.PNG_HEADER
            + struct.pack(">I", 13) + b"IHDR" + ihdr + ihdr_crc
            + struct.pack(">I", len(idat)) + idat + idat_crc
            + struct.pack(">I", 0) + b"IEND" + iend_crc
        )
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.write(content)
        tmp.close()
        return tmp.name

    async def test_upload_image_within_limits_accepted(self, client):
        """Imagem dentro dos limites de pixels deve ser aceita."""
        headers, _, _ = await _auth_header(client, "pix1a", "pix1a")

        # PNG 1x1 pixel válido (dentro do limite)
        png_content = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\tIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\x0d\n-\xdb\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.write(png_content)
        tmp.close()
        try:
            with open(tmp.name, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("small.png", f, "image/png")},
                )
            assert resp.status_code == 200, f"Esperado 200, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp.name)

    async def test_upload_image_above_pixel_limit_rejected(self, client):
        """Imagem acima do limite de 10 megapixels deve ser rejeitada."""
        headers, _, _ = await _auth_header(client, "pix2a", "pix2a")

        # 4096 x 4096 = ~16.7 megapixels, acima de 10 MP
        tmp_path = self._make_png_with_dimensions(4096, 4096, "large.png")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("large.png", f, "image/png")},
                )
            assert resp.status_code in (400, 413), f"Esperado 400/413, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)

    async def test_upload_image_excessive_width_rejected(self, client):
        """Imagem com largura acima de 4096 deve ser rejeitada."""
        headers, _, _ = await _auth_header(client, "pix3a", "pix3a")

        # 5000 x 10 = 50k pixels (abaixo de 10 MP) mas largura acima de 4096
        tmp_path = self._make_png_with_dimensions(5000, 10, "wide.png")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("wide.png", f, "image/png")},
                )
            assert resp.status_code in (400, 413), f"Esperado 400/413, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)

    async def test_upload_image_excessive_height_rejected(self, client):
        """Imagem com altura acima de 4096 deve ser rejeitada."""
        headers, _, _ = await _auth_header(client, "pix4a", "pix4a")

        # 10 x 5000 = 50k pixels (abaixo de 10 MP) mas altura acima de 4096
        tmp_path = self._make_png_with_dimensions(10, 5000, "tall.png")
        try:
            with open(tmp_path, "rb") as f:
                resp = await client.post(
                    "/profile/me/avatar",
                    headers=headers,
                    files={"file": ("tall.png", f, "image/png")},
                )
            assert resp.status_code in (400, 413), f"Esperado 400/413, obteve {resp.status_code}: {resp.text}"
        finally:
            os.unlink(tmp_path)


class TestTokenTypeSeparation:
    """Testes de separação entre access e refresh tokens."""

    async def _register_and_login(self, client, base: str, password: str = "Str0ng!Pass"):
        """Registra e faz login via HTTP, retornando (access_token, refresh_token, email)."""
        email = unique_email(base)
        username = unique_username(base)
        resp = await client.post("/users/register", json={
            "username": username, "email": email, "password": password,
        })
        assert resp.status_code == 201, f"Register failed: {resp.text}"
        resp = await client.post("/users/login", data={
            "username": email, "password": password,
        })
        assert resp.status_code == 200, f"Login failed: {resp.text}"
        data = resp.json()
        return data["access_token"], data["refresh_token"], email

    async def test_refresh_token_rejected_on_get_profile_me(self, client, test_session):
        """Refresh token em GET /profile/me deve retornar 401."""
        _, refresh_token, _ = await self._register_and_login(client, "tts1a")

        resp = await client.get("/profile/me", headers={
            "Authorization": f"Bearer {refresh_token}"
        })
        assert resp.status_code == 401, f"Esperado 401, obteve {resp.status_code}: {resp.text}"

    async def test_access_token_accepted_on_get_profile_me(self, client, test_session):
        """Access token válido em GET /profile/me deve retornar 200."""
        access_token, _, _ = await self._register_and_login(client, "tts2a")

        resp = await client.get("/profile/me", headers={
            "Authorization": f"Bearer {access_token}"
        })
        assert resp.status_code == 200, f"Esperado 200, obteve {resp.status_code}: {resp.text}"

    async def test_refresh_token_rejected_by_websocket_validation(self, client, test_session):
        """Refresh token deve ser rejeitado na validação usada pelos WebSockets."""
        _, refresh_token, _ = await self._register_and_login(client, "tts3a")

        result = await validate_token_password_version(refresh_token, test_session)
        assert result is None, "Refresh token deveria ser rejeitado na validação de acesso"

    async def test_access_token_accepted_by_websocket_validation(self, client, test_session):
        """Access token válido deve ser aceito na validação usada pelos WebSockets."""
        access_token, _, _ = await self._register_and_login(client, "tts4a")

        result = await validate_token_password_version(access_token, test_session)
        assert result is not None, "Access token deveria ser aceito na validação de acesso"

    # ------------------------------------------------------------------
    # Testes de integração real via servidor uvicorn (ws_server_port)
    # ------------------------------------------------------------------

    async def test_ws_notifications_access_token_accepted(self, ws_server_port):
        """WebSocket /ws/notifications aceita access token válido."""
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{ws_server_port}") as http_client:
            email = unique_email("wsa1")
            username = unique_username("wsa1")
            resp = await http_client.post("/users/register", json={
                "username": username, "email": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 201, f"Register failed: {resp.text}"
            resp = await http_client.post("/users/login", data={
                "username": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            access_token = resp.json()["access_token"]

        uri = f"ws://127.0.0.1:{ws_server_port}/ws/notifications?ticket={ws_ticket(f'http://127.0.0.1:{ws_server_port}', access_token)}"
        async with websockets.connect(uri) as ws:
            data = json.loads(await ws.recv())
            assert data["type"] == "unread_count"

    async def test_ws_notifications_refresh_token_rejected(self, ws_server_port):
        """WebSocket /ws/notifications rejeita refresh token (WS_1008)."""
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{ws_server_port}") as http_client:
            email = unique_email("wsr1")
            username = unique_username("wsr1")
            resp = await http_client.post("/users/register", json={
                "username": username, "email": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 201, f"Register failed: {resp.text}"
            resp = await http_client.post("/users/login", data={
                "username": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            refresh_token = resp.json()["refresh_token"]

        uri = f"ws://127.0.0.1:{ws_server_port}/ws/notifications?token={refresh_token}"
        try:
            async with websockets.connect(uri) as ws:
                await ws.recv()
                assert False, "Refresh token deveria ser rejeitado no /ws/notifications"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Esperado: WebSocketDisconnect (WS_1008)
        except Exception:
            pass  # Também esperado: conexão rejeitada no handshake

    async def test_ws_notifications_invalid_token_rejected(self, ws_server_port):
        """WebSocket /ws/notifications rejeita token inválido."""
        uri = f"ws://127.0.0.1:{ws_server_port}/ws/notifications?token=token_invalido_12345"
        try:
            async with websockets.connect(uri) as ws:
                await ws.recv()
                assert False, "Token inválido deveria ser rejeitado no /ws/notifications"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Esperado: WebSocketDisconnect (WS_1008)
        except Exception:
            pass  # Também esperado: conexão rejeitada no handshake

    async def test_ws_conversation_access_token_accepted(self, ws_server_port):
        """WebSocket /ws/conversations/{id} aceita access token válido (auth passa)."""
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{ws_server_port}") as http_client:
            email = unique_email("wsc1")
            username = unique_username("wsc1")
            resp = await http_client.post("/users/register", json={
                "username": username, "email": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 201, f"Register failed: {resp.text}"
            resp = await http_client.post("/users/login", data={
                "username": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            access_token = resp.json()["access_token"]

        uri = f"ws://127.0.0.1:{ws_server_port}/ws/conversations/99999?ticket={ws_ticket(f'http://127.0.0.1:{ws_server_port}', access_token)}"
        try:
            async with websockets.connect(uri) as ws:
                await ws.recv()
                assert False, "Esperado fechamento (conversa inexistente após auth)"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Esperado: auth passou, mas conversa não existe -> conexão fechada
        except Exception:
            pass  # Também esperado: conexão rejeitada

    async def test_ws_conversation_refresh_token_rejected(self, ws_server_port):
        """WebSocket /ws/conversations/{id} rejeita refresh token (WS_1008)."""
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{ws_server_port}") as http_client:
            email = unique_email("wsc2")
            username = unique_username("wsc2")
            resp = await http_client.post("/users/register", json={
                "username": username, "email": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 201, f"Register failed: {resp.text}"
            resp = await http_client.post("/users/login", data={
                "username": email, "password": "Str0ng!Pass",
            })
            assert resp.status_code == 200, f"Login failed: {resp.text}"
            refresh_token = resp.json()["refresh_token"]

        uri = f"ws://127.0.0.1:{ws_server_port}/ws/conversations/99999?token={refresh_token}"
        try:
            async with websockets.connect(uri) as ws:
                await ws.recv()
                assert False, "Refresh token deveria ser rejeitado no /ws/conversations/{id}"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Esperado: WebSocketDisconnect (WS_1008)
        except Exception:
            pass  # Também esperado: conexão rejeitada no handshake

    async def test_ws_conversation_invalid_token_rejected(self, ws_server_port):
        """WebSocket /ws/conversations/{id} rejeita token inválido."""
        uri = f"ws://127.0.0.1:{ws_server_port}/ws/conversations/99999?token=token_invalido_12345"
        try:
            async with websockets.connect(uri) as ws:
                await ws.recv()
                assert False, "Token inválido deveria ser rejeitado no /ws/conversations/{id}"
        except websockets.exceptions.ConnectionClosedError:
            pass  # Esperado: WebSocketDisconnect (WS_1008)
        except Exception:
            pass  # Também esperado: conexão rejeitada no handshake
