import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User as UserDB
from app.repository.user import UserRepository
from app.schemas.admin import TocTocRequest, TocTocResponse, AdminUserSearchResult
from app.websocket.connection_manager import notification_manager as manager
from app.websocket.presence import presence_manager

router = APIRouter(prefix="/admin", tags=["admin"])

# Cooldown: 1 envio por 10 segundos por admin
_last_send: dict[int, float] = {}


def _require_admin(current_user: UserDB) -> None:
    if not getattr(current_user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores.",
        )


@router.get("/users/search", response_model=list[AdminUserSearchResult])
async def search_users(
    q: str,
    current_user: UserDB = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    _require_admin(current_user)
    repo = UserRepository(session)
    users = await repo.search_users(q, limit=10)
    results = []
    for u in users:
        is_online = presence_manager.is_online(u.id)
        results.append(AdminUserSearchResult(
            id=u.id,
            username=u.username or "",
            display_name=u.display_name,
            is_online=is_online,
        ))
    # Sort: online users first, then by username
    results.sort(key=lambda r: (not r.is_online, r.username.lower()))
    return results


@router.post("/toc-toc", response_model=TocTocResponse)
async def send_toc_toc(
    data: TocTocRequest,
    current_user: UserDB = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    _require_admin(current_user)

    # Cooldown check
    now = time.time()
    last = _last_send.get(current_user.id, 0)
    if now - last < 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Aguarde alguns segundos antes de enviar novamente.",
        )

    repo = UserRepository(session)
    target = await repo.get_by_username(data.username.strip())
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )

    _last_send[current_user.id] = now

    # Check if target is online
    is_online = presence_manager.is_online(target.id)
    if not is_online:
            return TocTocResponse(status="offline", message="Usuário não está online.")

    # Send WebSocket event to all active connections of the user
    conns = presence_manager.get_connections_for_user(target.id)
    sent = False
    for cid, info in conns.items():
        try:
            await info.websocket.send_json({
                "type": "toc_toc",
                "data": {"from": current_user.username},
            })
            sent = True
        except Exception:
            pass
    if not sent:
        return TocTocResponse(status="offline", message="Usuário não está online.")

    return TocTocResponse(status="sent", message="Toc Toc enviado com sucesso.")
