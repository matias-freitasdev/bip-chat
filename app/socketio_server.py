import json

import socketio

from app.core.config import settings
from app.core.security import validate_token_password_version
from app.database.database import get_session
from app.services.notification import NotificationService
from app.repository.notification import NotificationRepository
from app.websocket.presence import presence_manager, ConnectionInfo
import uuid

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=settings.allowed_origins_list,
)


@sio.event
async def connect(sid, environ, auth):
    token = None
    if isinstance(auth, dict):
        token = auth.get("token")
    if not token:
        raise ConnectionRefusedError("missing token")
    async for session in get_session():
        user = await validate_token_password_version(token, session)
        if user is None:
            raise ConnectionRefusedError("invalid token")
        await sio.save_session(sid, {"user_id": user.id, "email": user.email})
        await sio.enter_room(sid, f"user:{user.id}")

        # presence register
        conn_id = str(uuid.uuid4())
        await presence_manager.register(ConnectionInfo(
            connection_id=conn_id,
            user_id=user.id,
            ws_type="notification",
            conversation_id=None,
            websocket=None,
        ))
        await sio.save_session(sid, {"user_id": user.id, "conn_id": conn_id})

        # unread count
        notif_service = NotificationService(session, notification_repo=NotificationRepository(session))
        unread = await notif_service.get_unread_count(user.id)
        await sio.emit("notification:unread_count", {"count": unread.count}, to=sid)

        # presence snapshot
        await sio.emit("presence:snapshot", {"online_users": presence_manager.get_online_user_ids()}, to=sid)
        break


@sio.event
async def disconnect(sid):
    sess = await sio.get_session(sid)
    conn_id = sess.get("conn_id") if sess else None
    if conn_id:
        await presence_manager.unregister(conn_id)


@sio.on("notification:mark_as_read")
async def notification_mark_as_read(sid, data, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    if not user_id:
        if callback:
            callback({"success": False, "error": {"code": "UNAUTHORIZED", "message": "unauthorized"}})
        return
    notification_id = (data or {}).get("notification_id")
    async for session in get_session():
        notif_service = NotificationService(session, notification_repo=NotificationRepository(session))
        if notification_id is not None:
            await notif_service.mark_as_read(notification_id=notification_id, recipient_id=user_id)
        unread = await notif_service.get_unread_count(user_id)
        await sio.emit("notification:unread_count", {"count": unread.count}, to=f"user:{user_id}")
        if callback:
            callback({"success": True, "data": {}})
        break


@sio.on("notification:mark_all_as_read")
async def notification_mark_all_as_read(sid, data=None, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    if not user_id:
        if callback:
            callback({"success": False, "error": {"code": "UNAUTHORIZED", "message": "unauthorized"}})
        return
    async for session in get_session():
        notif_service = NotificationService(session, notification_repo=NotificationRepository(session))
        await notif_service.mark_all_as_read(recipient_id=user_id)
        unread = await notif_service.get_unread_count(user_id)
        await sio.emit("notification:unread_count", {"count": unread.count}, to=f"user:{user_id}")
        if callback:
            callback({"success": True, "data": {}})
        break


from sqlmodel import select
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.services.conversation import ConversationService
from app.repository.friendship import FriendshipRepository

# ... (append before socket_app)

@sio.on("conversation:join")
async def conversation_join(sid, data, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    if not user_id:
        if callback: callback({"success": False, "error": {"code": "UNAUTHORIZED", "message": "unauthorized"}})
        return
    conversation_id = (data or {}).get("conversation_id")
    if conversation_id is None:
        if callback: callback({"success": False, "error": {"code": "INVALID_PAYLOAD", "message": "missing conversation_id"}})
        return
    async for session in get_session():
        # validate conversation exists
        conv = (await session.exec(select(Conversation).where(Conversation.id == conversation_id))).first()
        if conv is None:
            if callback: callback({"success": False, "error": {"code": "NOT_FOUND", "message": "conversation not found"}})
            return
        # participant check
        part = (await session.exec(select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        ))).first()
        if part is None:
            if callback: callback({"success": False, "error": {"code": "FORBIDDEN", "message": "not a participant"}})
            return
        await sio.enter_room(sid, f"conversation:{conversation_id}")
        if callback: callback({"success": True, "data": {}})
        break


@sio.on("conversation:leave")
async def conversation_leave(sid, data, callback=None):
    conversation_id = (data or {}).get("conversation_id")
    if conversation_id is not None:
        await sio.leave_room(sid, f"conversation:{conversation_id}")
    if callback: callback({"success": True, "data": {}})


@sio.on("message:send")
async def message_send(sid, data, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    if not user_id:
        if callback: callback({"success": False, "error": {"code": "UNAUTHORIZED", "message": "unauthorized"}})
        return
    conversation_id = (data or {}).get("conversation_id")
    content = (data or {}).get("content")
    reply_to_id = (data or {}).get("reply_to_id")
    client_request_id = (data or {}).get("client_request_id")
    if not conversation_id or not content or not content.strip():
        if callback: callback({"success": False, "error": {"code": "INVALID_PAYLOAD", "message": "invalid payload"}})
        return
    if len(content) > 5000:
        if callback: callback({"success": False, "error": {"code": "MESSAGE_TOO_LONG", "message": "message too long"}})
        return
    async for session in get_session():
        from app.models.user import User as UserDB
        user = await session.get(UserDB, user_id)
        if user is None:
            if callback: callback({"success": False, "error": {"code": "NOT_FOUND", "message": "user not found"}})
            return
        # participant check
        part = (await session.exec(select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        ))).first()
        if part is None:
            if callback: callback({"success": False, "error": {"code": "FORBIDDEN", "message": "not a participant"}})
            return
        service = ConversationService(session, friendship_repo=FriendshipRepository(session))
        try:
            persisted = await service.send_message(
                current_user=user,
                conversation_id=conversation_id,
                content=content.strip(),
                reply_to_id=reply_to_id,
                client_request_id=client_request_id,
            )
        except Exception as e:
            if callback: callback({"success": False, "error": {"code": "INTERNAL_ERROR", "message": str(e)}})
            return
        broadcast_message = {
            "id": persisted.id,
            "conversation_id": persisted.conversation_id,
            "sender_id": persisted.sender_id,
            "sender_name": user.display_name or user.username,
            "sender_avatar_url": user.avatar_url,
            "sender_frame_id": user.frame_id,
            "content": persisted.content,
            "created_at": persisted.created_at if persisted.created_at else "",
            "reply_to_id": persisted.reply_to_id,
            "reply_to_content": persisted.reply_to_content,
            "reply_to_sender_id": persisted.reply_to_sender_id,
            "reply_to_sender_name": persisted.reply_to_sender_name,
        }
        await sio.emit("message:new", broadcast_message, room=f"conversation:{conversation_id}", skip_sid=sid)
        if callback:
            callback({"success": True, "data": {"message": broadcast_message}})
        break


@sio.on("typing:start")
async def typing_start(sid, data=None, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    conversation_id = (data or {}).get("conversation_id")
    if user_id and conversation_id:
        await sio.emit("typing:start", {"user_id": user_id, "conversation_id": conversation_id}, room=f"conversation:{conversation_id}", skip_sid=sid)
    if callback: callback({"success": True, "data": {}})


@sio.on("typing:stop")
async def typing_stop(sid, data=None, callback=None):
    sess = await sio.get_session(sid)
    user_id = sess.get("user_id") if sess else None
    conversation_id = (data or {}).get("conversation_id")
    if user_id and conversation_id:
        await sio.emit("typing:stop", {"user_id": user_id, "conversation_id": conversation_id}, room=f"conversation:{conversation_id}", skip_sid=sid)
    if callback: callback({"success": True, "data": {}})

