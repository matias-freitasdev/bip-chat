import json
from fastapi import WebSocket, WebSocketDisconnect, Depends, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import validate_token_password_version
from app.database.database import get_session
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.repository.conversation import ConversationRepository
from app.repository.friendship import FriendshipRepository
from app.services.conversation import ConversationService
from fastapi import APIRouter
from app.websocket.connection_manager import manager, notification_manager
from app.websocket.presence import presence_manager, ConnectionInfo
import uuid

router = APIRouter(prefix="/ws", tags=["websocket"])


@router.websocket("/conversations/{conversation_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    conversation_id: int,
    token: str | None = None,
    session: "AsyncSession" = Depends(get_session),
):
    """WebSocket endpoint for real-time messaging."""
    # Accept the connection first, then authenticate
    await websocket.accept()

    # Step 1: Authenticate the connection via JWT token
    user = await validate_token_password_version(token, session)
    if user is None:
        try:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        except WebSocketDisconnect:
            pass
        return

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
            await websocket.close(code=status.WS_1003_BAD_DATA)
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

            try:
                presence_manager.update_heartbeat(notif_conn_id)
            except Exception:
                pass

            # Update heartbeat
            try:
                presence_manager.update_heartbeat(conn_id)
            except Exception:
                pass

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
            if event_type not in ("message", "typing:start", "typing:stop"):
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": "Unknown event type. Expected message, typing:start, or typing:stop.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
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
                message_create = MessageCreate(content=content.strip())
                service = ConversationService(
                    session,
                    friendship_repo=FriendshipRepository(session),
                )
                persisted_message = await service.send_message(
                    current_user=user,
                    conversation_id=conversation_id,
                    content=message_create.content,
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
    token: str | None = None,
    session: "AsyncSession" = Depends(get_session),
):
    """WebSocket endpoint for real-time notifications (independent from conversations)."""
    # Accept the connection first, then authenticate
    await websocket.accept()

    # Step 1: Authenticate the connection via JWT token
    user = await validate_token_password_version(token, session)
    if user is None:
        try:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        except WebSocketDisconnect:
            pass
        return

    # Step 2: Connect the user to the notification stream
    await notification_manager.connect(user.id, websocket)

    # Send unread count immediately after connecting
    from app.services.notification import NotificationService
    from app.repository.notification import NotificationRepository
    notification_service = NotificationService(
        session,
        notification_repo=NotificationRepository(session),
    )
    unread = await notification_service.get_unread_count(user.id)
    try:
        await websocket.send_json(
            {
                "type": "unread_count",
                "data": {"count": unread.count},
            }
        )
    except Exception:
        pass

    # Send presence snapshot
    try:
        await websocket.send_json({
            "type": "presence:snapshot",
            "data": {"online_users": presence_manager.get_online_user_ids()},
        })
    except Exception:
        pass

    # Register in presence manager (triggers broadcast to others)
    notif_conn_id = str(uuid.uuid4())
    await presence_manager.register(ConnectionInfo(
        connection_id=notif_conn_id,
        user_id=user.id,
        ws_type="notification",
        conversation_id=None,
        websocket=websocket,
    ))

    # Keep the connection alive and handle incoming messages (e.g., mark as read)
    try:
        while True:
            raw_data = await websocket.receive_text()

            try:
                import json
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

            event_type: str | None = data.get("type")
            notification_id = data.get("notification_id")

            if event_type == "mark_as_read" and notification_id is not None:
                from app.services.notification import NotificationService
                notification_service = NotificationService(
                    session,
                    notification_repo=NotificationRepository(session),
                )
                updated = await notification_service.mark_as_read(
                    notification_id=notification_id,
                    recipient_id=user.id,
                )
                if updated:
                    unread = await notification_service.get_unread_count(user.id)
                    try:
                        await websocket.send_json(
                            {
                                "type": "unread_count",
                                "data": {"count": unread.count},
                            }
                        )
                    except Exception:
                        break
            elif event_type == "mark_all_as_read":
                from app.services.notification import NotificationService
                notification_service = NotificationService(
                    session,
                    notification_repo=NotificationRepository(session),
                )
                await notification_service.mark_all_as_read(recipient_id=user.id)
                unread = await notification_service.get_unread_count(user.id)
                try:
                    await websocket.send_json(
                        {
                            "type": "unread_count",
                            "data": {"count": unread.count},
                        }
                    )
                except Exception:
                    break
            else:
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": "Unknown event type. Use mark_as_read or mark_all_as_read.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
                except Exception:
                    break
                continue

    except WebSocketDisconnect:
        pass
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"WebSocket notification error: {e}")
    finally:
        await presence_manager.unregister(notif_conn_id)
        notification_manager.disconnect(user.id, websocket)