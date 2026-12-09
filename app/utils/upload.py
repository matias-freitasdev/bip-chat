import io
import uuid
from pathlib import Path

from fastapi import UploadFile, HTTPException, status
from PIL import Image

from app.services.storage import (
    LOCAL_ROOT,
    StorageError,
    delete_url,
    local_path,
    save_bytes,
)

# Compatibilidade com código/testes que referenciam o diretório local.
UPLOAD_DIR = LOCAL_ROOT

# Configurações
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB
MAX_BANNER_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_BANNER_VIDEO_SIZE = 15 * 1024 * 1024  # 15 MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".webm"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp", "video/mp4", "video/webm"}

# Limites de dimensões para prevenir decompression bomb / consumo excessivo de memória
MAX_IMAGE_PIXELS = 10 * 1024 * 1024  # 10 megapixels
MAX_IMAGE_DIMENSION = 4096  # largura ou altura máxima em pixels

# Magic bytes (assinaturas) por formato
MAGIC_BYTES = {
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xFF\xD8\xFF",
    ".jpeg": b"\xFF\xD8\xFF",
    ".webp": b"RIFF",
    ".mp4": b"ftyp",  # MP4: box type 'ftyp' nos bytes 4-8
    ".webm": b"\x1a\x45\xdf\xa3",  # WebM: cabeçalho EBML
}


def _validate_image_file(file: UploadFile, max_size: int) -> None:
    """Validar extensão, tipo MIME informado pelo cliente e tamanho."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nome de arquivo não informado",
        )

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Extensão não permitida. Use: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tipo MIME não permitido: {file.content_type}",
        )


def _validate_image_content(content: bytes, ext: str) -> None:
    """Validar magic bytes e que o conteúdo realmente decodifica como imagem.

    Não confia apenas na extensão ou no Content-Type informado pelo cliente.
    """
    # 1. Magic bytes / assinatura do arquivo
    signature = MAGIC_BYTES.get(ext)
    if signature is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Extensão de imagem não suportada.",
        )

    if ext == ".webp":
        # WebP: começa com RIFF e tem WEBP nos bytes 8-11
        if not content.startswith(b"RIFF") or content[8:12] != b"WEBP":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo do arquivo não corresponde a uma imagem WebP válida.",
            )
    else:
        if not content.startswith(signature):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo do arquivo não corresponde a uma imagem válida.",
            )

    # 2. Verificar se o conteúdo realmente pode ser decodificado como imagem
    #    e aplicar limites de dimensões antes da decodificação completa
    try:
        img = Image.open(io.BytesIO(content))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O conteúdo do arquivo não é uma imagem válida.",
        )

    # 2a. Verificar dimensões antes de carregar os pixels (protege contra decompression bomb)
    try:
        width, height = img.size
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não foi possível ler as dimensões da imagem.",
        )

    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"Dimensões da imagem excedem o limite máximo de "
                f"{MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION} pixels. "
                f"Recebido: {width}x{height}."
            ),
        )

    total_pixels = width * height
    if total_pixels > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"Quantidade de pixels excede o limite máximo de {MAX_IMAGE_PIXELS}. "
                f"Recebido: {total_pixels} pixels ({width}x{height})."
            ),
        )

    # 2b. Carregar os pixels para garantir que a imagem é decodificável
    try:
        img.load()
    except Image.DecompressionBombError:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Imagem muito grande para processamento (decompression bomb).",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O conteúdo do arquivo não é uma imagem decodificável.",
        )


def _validate_video_content(content: bytes, ext: str) -> None:
    """Validar magic bytes de arquivos de vídeo.

    Não usa PIL: vídeos não são decodificáveis como imagens.
    Apenas confirma que a assinatura do arquivo é válida.
    """
    signature = MAGIC_BYTES.get(ext)
    if signature is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Extensão de vídeo não suportada.",
        )

    if ext == ".mp4":
        # MP4: o box 'ftyp' deve aparecer nos bytes 4-8 (após o tamanho do primeiro box)
        if len(content) < 8 or content[4:8] != b"ftyp":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo do arquivo não corresponde a um vídeo MP4 válido.",
            )
    elif ext == ".webm":
        # WebM: cabeçalho EBML nos primeiros 4 bytes
        if not content.startswith(b"\x1a\x45\xdf\xa3"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo do arquivo não corresponde a um vídeo WebM válido.",
            )


def _generate_safe_filename(original_filename: str) -> str:
    """Gerar nome de arquivo seguro e único."""
    ext = Path(original_filename).suffix.lower()
    return f"{uuid.uuid4().hex}{ext}"


async def save_avatar(file: UploadFile, user_id: int) -> str:
    """Salvar arquivo de avatar e retornar a URL relativa."""
    _validate_image_file(file, MAX_AVATAR_SIZE)

    # Ler conteúdo para validar tamanho e conteúdo real da imagem
    content = file.file.read()
    if len(content) > MAX_AVATAR_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo muito grande. Limite: {MAX_AVATAR_SIZE // (1024 * 1024)} MB",
        )

    ext = Path(file.filename).suffix.lower()
    _validate_image_content(content, ext)

    filename = _generate_safe_filename(file.filename)
    try:
        return await save_bytes(f"avatars/{filename}", content, file.content_type)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível armazenar a imagem. Tente novamente.",
        ) from exc


async def save_banner(file: UploadFile, user_id: int) -> str:
    """Salvar arquivo de banner e retornar a URL relativa."""
    ext = Path(file.filename).suffix.lower()
    is_video = ext in {".mp4", ".webm"}
    max_size = MAX_BANNER_VIDEO_SIZE if is_video else MAX_BANNER_IMAGE_SIZE

    _validate_image_file(file, max_size)

    content = file.file.read()
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo muito grande. Limite: {max_size // (1024 * 1024)} MB",
        )

    if is_video:
        _validate_video_content(content, ext)
    else:
        _validate_image_content(content, ext)

    filename = _generate_safe_filename(file.filename)
    try:
        return await save_bytes(f"banners/{filename}", content, file.content_type)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível armazenar o banner. Tente novamente.",
        ) from exc


async def save_group_image(file: UploadFile, group_id: uuid.UUID) -> str:
    """Salvar imagem de perfil do grupo e retornar a URL relativa."""
    _validate_image_file(file, MAX_AVATAR_SIZE)

    content = file.file.read()
    if len(content) > MAX_AVATAR_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo muito grande. Limite: {MAX_AVATAR_SIZE // (1024 * 1024)} MB",
        )

    ext = Path(file.filename).suffix.lower()
    _validate_image_content(content, ext)

    filename = f"{group_id.hex}-{uuid.uuid4().hex}{ext}"
    try:
        return await save_bytes(f"groups/{filename}", content, file.content_type)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível armazenar a imagem do grupo. Tente novamente.",
        ) from exc


async def remove_file(url: str | None) -> None:
    """Remover arquivo do armazenamento (best-effort)."""
    await delete_url(url)


def get_file_path(url: str | None) -> Path | None:
    """Retornar o caminho local legado, se o arquivo existir."""
    path = local_path(url)
    return path if path is not None and path.exists() else None
