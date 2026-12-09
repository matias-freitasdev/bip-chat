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
        # Sem head_object: a existência é decidida pelo próprio B2 no GET.
        signed = await storage.presigned_url(url)
        if not signed:
            # Falha ao assinar não significa "arquivo ausente".
            raise HTTPException(
                status_code=503,
                detail="Não foi possível gerar a URL de acesso ao arquivo",
            )
        return RedirectResponse(signed, status_code=307)

    raise HTTPException(status_code=404, detail="Arquivo não encontrado")
