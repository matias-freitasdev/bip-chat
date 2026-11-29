from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import JSONResponse
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.user import User
from app.schemas.notification import (
    NotificationCreateRequest,
    NotificationRead,
    UnreadCountResponse,
    NotificationMarkAllReadResponse,
)
from app.services.notification import NotificationService
from app.repository.notification import NotificationRepository


router = APIRouter(prefix="/notifications", tags=["notifications"])


def get_notification_service(session: AsyncSession = Depends(get_session)) -> NotificationService:
    return NotificationService(
        session,
        notification_repo=NotificationRepository(session),
    )


@router.post(
    "/",
    response_model=NotificationRead,
)
async def create_notification(
    data: NotificationCreateRequest,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    """Criar uma notificação para um destinatário."""
    notification, created = await service.create_notification(
        recipient_id=data.recipient_id,
        actor_id=current_user.id,
        type=data.type,
        title=data.title,
        content=data.content,
        event_source_id=data.event_source_id,
        event_source_type=data.event_source_type,
        data=data.data,
    )
    if created:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=notification.model_dump(mode="json"))
    return notification


@router.get("/", response_model=list[NotificationRead])
async def list_notifications(
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Listar notificações do usuário autenticado."""
    return await service.list_notifications(
        recipient_id=current_user.id,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    """Obter a quantidade de notificações não lidas do usuário."""
    return await service.get_unread_count(recipient_id=current_user.id)


@router.patch("/{notification_id}/read", response_model=NotificationRead)
async def mark_as_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    """Marcar uma notificação como lida (apenas se pertencer ao usuário)."""
    notification = await service.mark_as_read(
        notification_id=notification_id,
        recipient_id=current_user.id,
    )
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notificação não encontrada",
        )
    return notification


@router.patch("/read-all", response_model=NotificationMarkAllReadResponse)
async def mark_all_as_read(
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    """Marcar todas as notificações não lidas do usuário como lidas."""
    marked_count = await service.mark_all_as_read(recipient_id=current_user.id)
    return NotificationMarkAllReadResponse(marked_count=marked_count)


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
):
    """Excluir uma notificação (apenas se pertencer ao usuário)."""
    deleted = await service.delete_notification(
        notification_id=notification_id,
        recipient_id=current_user.id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notificação não encontrada",
        )
    return None
