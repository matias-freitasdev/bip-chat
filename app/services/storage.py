"""Armazenamento dos uploads do Bip Chat.

Produção: Backblaze B2 pela API compatível com S3 (bucket privado).
Desenvolvimento/testes: disco local (quando não há credenciais B2).

As URLs públicas continuam no formato ``/uploads/<kind>/<arquivo>`` para
preservar os caminhos já gravados no banco. O roteador de mídia resolve a URL
para um objeto assíncrono do B2 (URL assinada) ou para um arquivo local legado.
"""

import asyncio
import logging
import mimetypes
import os
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

LOCAL_ROOT = Path("uploads")
UPLOADS_PREFIX = "uploads"
_client_cache = None
# Evita uploads duplicados do mesmo arquivo legado em requisições concorrentes.
_backfill_locks: dict[str, asyncio.Lock] = {}


class StorageError(Exception):
    """Falha ao comunicar com o armazenamento remoto."""


def is_configured() -> bool:
    return bool(
        settings.B2_KEY_ID
        and settings.B2_APPLICATION_KEY
        and settings.B2_S3_ENDPOINT
        and settings.B2_BUCKET_NAME
    )


def _create_client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.B2_S3_ENDPOINT,
        aws_access_key_id=settings.B2_KEY_ID,
        aws_secret_access_key=settings.B2_APPLICATION_KEY,
        region_name=settings.B2_REGION or None,
        config=Config(signature_version="s3v4"),
    )


def _get_client():
    global _client_cache
    if _client_cache is None:
        _client_cache = _create_client()
    return _client_cache


def reset_client() -> None:
    """Descartar o cliente em cache (útil em testes e troca de configuração)."""
    global _client_cache
    _client_cache = None


def key_from_url(url: str | None) -> str | None:
    """Mapear ``/uploads/avatars/x.png`` para a chave ``avatars/x.png``.

    Rejeita caminhos com traversal ou vazios.
    """
    if not url:
        return None
    path = url.split("?", 1)[0].split("#", 1)[0].lstrip("/")
    if path.startswith(f"{UPLOADS_PREFIX}/"):
        path = path[len(UPLOADS_PREFIX) + 1:]
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def url_from_key(key: str) -> str:
    return f"/uploads/{key}"


def local_path(url: str | None) -> Path | None:
    """Caminho local correspondente, garantido dentro de LOCAL_ROOT."""
    key = key_from_url(url)
    if not key:
        return None
    root = LOCAL_ROOT.resolve()
    candidate = (LOCAL_ROOT / key).resolve()
    if candidate != root and not str(candidate).startswith(str(root) + os.sep):
        return None
    return candidate


def _write_local(key: str, content: bytes) -> Path:
    path = LOCAL_ROOT / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _upload_sync(key: str, content: bytes, content_type: str | None) -> None:
    extra = {"CacheControl": "private, max-age=31536000, immutable"}
    if content_type:
        extra["ContentType"] = content_type
    _get_client().put_object(
        Bucket=settings.B2_BUCKET_NAME,
        Key=key,
        Body=content,
        **extra,
    )


def _delete_sync(key: str) -> None:
    _get_client().delete_object(Bucket=settings.B2_BUCKET_NAME, Key=key)


def _exists_sync(key: str) -> bool:
    try:
        _get_client().head_object(Bucket=settings.B2_BUCKET_NAME, Key=key)
        return True
    except Exception as exc:
        response = getattr(exc, "response", None) or {}
        code = str(((response.get("Error") or {}).get("Code")) or "").lower()
        if code in ("404", "notfound", "nosuchkey"):
            return False
        raise


def _presign_sync(key: str, expires_in: int) -> str:
    return _get_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.B2_BUCKET_NAME, "Key": key},
        ExpiresIn=expires_in,
    )


async def save_bytes(key: str, content: bytes, content_type: str | None = None) -> str:
    """Salvar bytes e devolver a URL pública relativa compatível."""
    if is_configured():
        try:
            await asyncio.to_thread(_upload_sync, key, content, content_type)
        except Exception as exc:
            logger.exception("Falha ao enviar %s para o B2", key)
            raise StorageError("Falha ao armazenar a imagem") from exc
        # Mantém uma cópia local? Não: o B2 é a fonte de verdade.
        return url_from_key(key)

    _write_local(key, content)
    return url_from_key(key)


async def delete_url(url: str | None) -> None:
    """Excluir do B2 e do disco local (best-effort, nunca levanta erro)."""
    key = key_from_url(url)
    if not key:
        return

    if is_configured():
        try:
            await asyncio.to_thread(_delete_sync, key)
        except Exception:
            logger.exception("Falha ao excluir %s do B2", key)

    path = local_path(url)
    if path is not None:
        try:
            if path.exists():
                path.unlink()
        except OSError:
            logger.exception("Falha ao excluir %s do disco local", path)


async def object_exists(url: str | None) -> bool:
    key = key_from_url(url)
    if not key or not is_configured():
        return False
    try:
        return await asyncio.to_thread(_exists_sync, key)
    except Exception as exc:
        logger.exception("Falha ao consultar %s no B2", key)
        raise StorageError("Armazenamento indisponível") from exc


async def presigned_url(
    url: str | None, expires_in: int | None = None
) -> str | None:
    key = key_from_url(url)
    if not key or not is_configured():
        return None
    ttl = expires_in or settings.B2_PRESIGNED_URL_TTL_SECONDS
    try:
        return await asyncio.to_thread(_presign_sync, key, ttl)
    except Exception:
        logger.exception("Falha ao assinar URL de %s", key)
        return None


async def backfill_local(url: str | None) -> None:
    """Enviar ao B2 um arquivo legado que ainda exista no disco local.

    Não sobrescreve objetos já existentes e não duplica uploads concorrentes
    do mesmo arquivo. Nunca levanta erro (best-effort).
    """
    key = key_from_url(url)
    path = local_path(url)
    if not key or path is None or not path.is_file() or not is_configured():
        return

    lock = _backfill_locks.setdefault(key, asyncio.Lock())
    async with lock:
        try:
            if await object_exists(url):
                return
            content = path.read_bytes()
            content_type = mimetypes.guess_type(path.name)[0]
            await asyncio.to_thread(_upload_sync, key, content, content_type)
        except Exception:
            logger.exception("Falha no backfill de %s para o B2", key)
