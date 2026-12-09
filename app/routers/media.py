"""Entrega dos arquivos enviados (avatares, banners e imagens de grupo).

As URLs públicas permanecem ``/uploads/<kind>/<arquivo>`` (compatíveis com os
caminhos já gravados no banco). Em produção o objeto vive no Backblaze B2
(bucket privado) e é entregue por URL assinada de curta duração; arquivos
legados ainda presentes no disco local são servidos e copiados ao B2.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from app.services import storage

router = APIRouter(tags=["media"])


@router.get("/uploads/{path:path}")
async def serve_upload(path: str):
    url = f"/uploads/{path}"

    local = storage.local_path(url)
    if local is not None and local.is_file():
        # Compatibilidade com arquivos antigos que ainda estejam no disco.
        await storage.backfill_local(url)
        return FileResponse(local)

    if storage.is_configured():
        try:
            exists = await storage.object_exists(url)
        except storage.StorageError:
            raise HTTPException(status_code=503, detail="Armazenamento indisponível")
        if exists:
            signed = await storage.presigned_url(url)
            if signed:
                return RedirectResponse(signed, status_code=307)

    raise HTTPException(status_code=404, detail="Arquivo não encontrado")
