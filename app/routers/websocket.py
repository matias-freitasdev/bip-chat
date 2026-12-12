import json
from fastapi import WebSocket, WebSocketDisconnect, Depends, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import get_current_user
from app.database.database import get_session
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.user import User
from app.repository.conversation import ConversationRepository
from app.repository.friendship import FriendshipRepository
from app.services.conversation import ConversationService
from fastapi import APIRouter
from app.websocket.connection_manager import manager, notification_manager
from app.websocket.presence import presence_manager, ConnectionInfo
from app.websocket.tickets import ws_ticket_store
import uuid

router = APIRouter(prefix="/ws", tags=["websocket"])


async def _authenticate_ws(
    session: AsyncSession,
    ticket: str | None,
    subprotocols: list[str] | None = None,
) -> User | None:
    """Autenticar o handshake exclusivamente por ticket efêmero.

    O ticket pode vir pelo subprotocolo ``bip-ticket.<valor>`` (não aparece em
    logs de URL) ou pela query ``?ticket=`` (compatibilidade). JWT de acesso
    não é aceito na URL.
    """
    if not ticket:
        prefix = "bip-ticket."
        for value in subprotocols or []:
            if isinstance(value, str) and value.startswith(prefix):
                ticket = value[len(prefix):]
                break

    if not ticket:
        return None

    entry = ws_ticket_store.consume(ticket)
    if entry is None:
        return None
    user = await session.get(User, entry.user_id)
    if user is None:
        return None
    if (user.password_version or 0) != entry.password_version:
        return None
    return user


def _select_subprotocol(subprotocols: list[str] | None) -> str | None:
    """Escolher um subprotocolo para a resposta 101.

    O navegador rejeita o handshake (1006) se o cliente ofereceu
    subprotocolos e o servidor não selecionar nenhum. Só aceitamos os
    protocolos conhecidos do Bip.
    """
    for value in subprotocols or []:
        if value == "bip-v1" or value.startswith("bip-ticket."):
            return value
    return None


@router.post("/tickets")
async def create_ws_ticket(
    current_user: User = Depends(get_current_user),
):
    """Trocar o access token (header) por um ticket efêmero de WebSocket."""
    ticket = ws_ticket_store.issue(
        user_id=current_user.id,
        password_version=current_user.password_version or 0,
    )
    return {"ticket": ticket, "expires_in": ws_ticket_store.ttl_seconds}


@router.websocket("/conversations/{conversation_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    conversation_id: int,
    ticket: str | None = None,
    session: "AsyncSession" = Depends(get_session),
):
    """WebSocket endpoint for real-time messaging."""
    # Step 1: Authenticate the connection BEFORE accepting
    user = await _authenticate_ws(
        session,
        ticket,
        subprotocols=websocket.scope.get("subprotocols") or [],
    )
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Accept the connection now that authentication succeeded
    await websocket.accept(
        subprotocol=_select_subprotocol(websocket.scope.get("subprotocols"))
    )

    # Step 2: Verify that the conversation exists
    conv_statement = select(Conversation).where(Conversation.id == conversation_id)
    conv_result = await session.exec(conv_statement)
    conversation = conv_result.first()
    if conversation is None:
        try:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        except WebSocketDisconnect:
            pass
        return

    # Step 3: Block access to orphaned conversations (group conversations without a Channel)
    if conversation.group_id is not None:
        from app.models.channel import Channel

        channel_statement = select(Channel).where(
            Channel.conversation_id == conversation_id
        )
        channel_result = await session.exec(channel_statement)
        channel = channel_result.first()
        if channel is None:
            try:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            except WebSocketDisconnect:
                pass
            return

    # Step 4: Verify that the authenticated user is a participant
    participant_statement = select(ConversationParticipant).where(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user.id,
    )
    participant_result = await session.exec(participant_statement)
    is_participant = participant_result.first() is not None
    if not is_participant:
        try:
            await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
        except WebSocketDisconnect:
            pass
        return

    # Step 5: Connect and capture session token for immediate revocation detection
    session_token = await manager.connect(conversation_id, user.id, websocket)

    # Register in presence manager
    conn_id = str(uuid.uuid4())
    await presence_manager.register(ConnectionInfo(
        connection_id=conn_id,
        user_id=user.id,
        ws_type="conversation",
        conversation_id=conversation_id,
        websocket=websocket,
    ))

    # Handle incoming messages
    try:
        while True:
            raw_data = await websocket.receive_text()

            # Validate session token on every message: if user was kicked/removed,
            # the token will differ and the connection is terminated immediately.
            if not manager.is_session_valid(conversation_id, user.id, session_token):
                try:
                    await websocket.close(code=1008, reason="session_revoked")
                except Exception:
                    break
                return

            # Try to parse JSON
            try:
                data = json.loads(raw_data)
            except json.JSONDecodeError:
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "INVALID_JSON",
                        "message": "Invalid JSON payload.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

            # Validate the event type
            event_type: str | None = data.get("type")
            if event_type not in (
                "message",
                "typing:start",
                "typing:stop",
                "heartbeat",
                "heartbeat_ack",
            ):
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": (
                            "Unknown event type. Expected message, typing:start, "
                            "typing:stop, heartbeat or heartbeat_ack."
                        ),
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

            # Somente eventos reconhecidos contam como atividade da conexão.
            try:
                presence_manager.update_heartbeat(conn_id)
            except Exception:
                pass

            # Heartbeat de aplicação: responde ecoando o timestamp, sem
            # persistir nada, sem notificar e sem entrar na conversa.
            if event_type in ("heartbeat", "heartbeat_ack"):
                if event_type == "heartbeat":
                    payload = data.get("data")
                    timestamp = (
                        payload.get("timestamp")
                        if isinstance(payload, dict)
                        else None
                    )
                    try:
                        await websocket.send_json({
                            "type": "heartbeat_ack",
                            "data": {"timestamp": timestamp},
                        })
                    except Exception:
                        break
                continue

            # Handle typing indicators (no persistence, broadcast only)
            if event_type in ("typing:start", "typing:stop"):
                typing_data = {
                    "user_id": user.id,
                    "user_name": user.display_name or user.username,
                    "conversation_id": conversation_id,
                }
                broadcast_message = {
                    "type": event_type,
                    "data": typing_data,
                }
                await manager.broadcast_to_conversation(
                    conversation_id, broadcast_message, exclude_user_id=user.id
                )
                try:
                    await websocket.send_json(broadcast_message)
                except Exception:
                    break
                continue

            # Extract and validate content
            content: str | None = data.get("content")
            if not content or not content.strip():
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "INVALID_MESSAGE",
                        "message": "Message content cannot be empty.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

            if len(content) > 5000:
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "MESSAGE_TOO_LONG",
                        "message": "Message content cannot exceed 5000 characters.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

            # Persist the message to database
            try:
                from app.schemas.message import MessageCreate
                message_create = MessageCreate(
                    content=content.strip(),
                    reply_to_id=data.get("reply_to_id"),
                    client_request_id=data.get("client_request_id"),
                )
                service = ConversationService(
                    session,
                    friendship_repo=FriendshipRepository(session),
                )
                persisted_message, created = await service.send_message_with_status(
                    current_user=user,
                    conversation_id=conversation_id,
                    content=message_create.content,
                    reply_to_id=message_create.reply_to_id,
                    client_request_id=message_create.client_request_id,
                )
            except Exception as e:
                import logging
                logging.getLogger(__name__).error(f"Database error: {e}")
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "INTERNAL_ERROR",
                        "message": "An error occurred while persisting the message.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

            # Build the response using the persisted message
            response = persisted_message

            # Broadcast the message to connected participants
            broadcast_message = {
                "type": "message",
                "data": {
                    "id": response.id,
                    "conversation_id": response.conversation_id,
                    "sender_id": response.sender_id,
                    "sender_name": user.display_name or user.username,
                    "sender_avatar_url": user.avatar_url,
                    "sender_frame_id": user.frame_id,
                    "content": response.content,
                    "created_at": response.created_at if response.created_at else "",
                    "reply_to_id": response.reply_to_id,
                    "reply_to_content": response.reply_to_content,
                    "reply_to_sender_id": response.reply_to_sender_id,
                    "reply_to_sender_name": response.reply_to_sender_name,
                },
            }

            # Broadcast a mensagem aos demais participantes apenas quando ela
            # foi criada agora. Reenvios idempotentes não duplicam o evento.
            if created:
                await manager.broadcast_to_conversation(
                    conversation_id, broadcast_message, exclude_user_id=user.id
                )

            # Send confirmation to the sender
            try:
                await websocket.send_json(broadcast_message)
            except Exception:
                break

    except WebSocketDisconnect:
        pass
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"WebSocket error: {e}")
    finally:
        await presence_manager.unregister(conn_id)
        manager.disconnect(conversation_id, user.id, websocket)
        if conversation_id in manager.connections and not manager.connections[conversation_id]:
            del manager.connections[conversation_id]



@router.websocket("/notifications")
async def notifications_websocket(
    websocket: WebSocket,
    ticket: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    """WebSocket endpoint for real-time notifications."""

    import logging

    logger = logging.getLogger(__name__)

    user = await _authenticate_ws(
        session,
        ticket,
        subprotocols=websocket.scope.get("subprotocols") or [],
    )

    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept(
        subprotocol=_select_subprotocol(websocket.scope.get("subprotocols"))
    )

    notif_conn_id = str(uuid.uuid4())
    manager_connected = False
    presence_registered = False

    try:
        await notification_manager.connect(user.id, websocket)
        manager_connected = True

        await presence_manager.register(
            ConnectionInfo(
                connection_id=notif_conn_id,
                user_id=user.id,
                ws_type="notification",
                conversation_id=None,
                websocket=websocket,
            )
        )
        presence_registered = True

        from app.services.notification import NotificationService
        from app.repository.notification import NotificationRepository

        notification_service = NotificationService(
            session,
            notification_repo=NotificationRepository(session),
        )

        unread = await notification_service.get_unread_count(user.id)

        await websocket.send_json({
            "type": "unread_count",
            "data": {"count": unread.count},
        })

        await websocket.send_json({
            "type": "presence:snapshot",
            "data": {
                "online_users": presence_manager.get_online_user_ids()
            },
        })

        while True:
            raw_data = await websocket.receive_text()

            try:
                data = json.loads(raw_data)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "data": {
                        "code": "INVALID_JSON",
                        "message": "Invalid JSON payload.",
                    },
                })
                continue

            event_type = data.get("type")
            notification_id = data.get("notification_id")

            if event_type not in (
                "mark_as_read",
                "mark_all_as_read",
                "heartbeat",
                "heartbeat_ack",
            ):
                await websocket.send_json({
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": (
                            "Unknown event type. Use mark_as_read, "
                            "mark_all_as_read or heartbeat."
                        ),
                    },
                })
                continue

            # Somente eventos reconhecidos contam como atividade da conexão.
            presence_manager.update_heartbeat(notif_conn_id)

            # Heartbeat de aplicação: não é notificação nem evento de conversa.
            if event_type in ("heartbeat", "heartbeat_ack"):
                if event_type == "heartbeat":
                    payload = data.get("data")
                    timestamp = (
                        payload.get("timestamp")
                        if isinstance(payload, dict)
                        else None
                    )
                    await websocket.send_json({
                        "type": "heartbeat_ack",
                        "data": {"timestamp": timestamp},
                    })
                continue

            if event_type == "mark_as_read" and notification_id is not None:
                updated = await notification_service.mark_as_read(
                    notification_id=notification_id,
                    recipient_id=user.id,
                )

                if updated:
                    unread = await notification_service.get_unread_count(user.id)

                    await websocket.send_json({
                        "type": "unread_count",
                        "data": {"count": unread.count},
                    })

            elif event_type == "mark_all_as_read":
                await notification_service.mark_all_as_read(
                    recipient_id=user.id
                )

                unread = await notification_service.get_unread_count(user.id)

                await websocket.send_json({
                    "type": "unread_count",
                    "data": {"count": unread.count},
                })

            else:
                await websocket.send_json({
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": (
                            "Unknown event type. Use mark_as_read "
                            "or mark_all_as_read."
                        ),
                    },
                })

    except WebSocketDisconnect:
        logger.info("Notification WebSocket disconnected: user_id=%s", user.id)

    except Exception:
        logger.exception(
            "Notification WebSocket error: user_id=%s",
            user.id,
        )

    finally:
        if presence_registered:
            await presence_manager.unregister(notif_conn_id)

        if manager_connected:
            notification_manager.disconnect(user.id, websocket)
