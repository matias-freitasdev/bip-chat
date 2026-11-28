import json
from fastapi import WebSocket, WebSocketDisconnect, Depends, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import verify_token
from app.database.database import get_session
from app.models.user import User as UserDB
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.repository.conversation import ConversationRepository
from app.repository.friendship import FriendshipRepository
from app.repository.user import UserRepository
from app.services.conversation import ConversationService
from app.websocket.connection_manager import ConnectionManager

manager = ConnectionManager()

from fastapi import APIRouter

router = APIRouter(prefix="/ws", tags=["websocket"])


@router.websocket("/conversations/{conversation_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    conversation_id: int,
    token: str | None = None,
    session: "AsyncSession" = Depends(get_session),
):
    """WebSocket endpoint for real-time messaging."""
    # Step 1: Authenticate the connection via JWT token
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    payload = await verify_token(token)
    if payload is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Step 2: Identify the authenticated user from JWT
    email: str | None = payload.get("sub")
    if email is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Step 3: Verify that the user exists
    statement = select(UserDB).where(UserDB.email == email)
    user_result = await session.exec(statement)
    user = user_result.first()
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Step 4: Verify that the conversation exists
    conv_statement = select(Conversation).where(Conversation.id == conversation_id)
    conv_result = await session.exec(conv_statement)
    conversation = conv_result.first()
    if conversation is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Step 5: Verify that the authenticated user is a participant
    participant_statement = select(ConversationParticipant).where(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user.id,
    )
    participant_result = await session.exec(participant_statement)
    is_participant = participant_result.first() is not None
    if not is_participant:
        await websocket.close(code=status.WS_1003_BAD_DATA)
        return

    # Authentication and authorization successful - accept the connection
    await websocket.accept()

    # Connect the user to the conversation room
    await manager.connect(conversation_id, user.id, websocket)

    # Handle incoming messages
    try:
        while True:
            raw_data = await websocket.receive_text()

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
            if event_type != "message":
                error_event = {
                    "type": "error",
                    "data": {
                        "code": "UNKNOWN_EVENT",
                        "message": "Unknown event type. Expected message.",
                    },
                }
                try:
                    await websocket.send_json(error_event)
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
                    "content": response.content,
                    "created_at": response.created_at if response.created_at else "",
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
        manager.disconnect(conversation_id, user.id, websocket)
        if conversation_id in manager.connections and not manager.connections[conversation_id]:
            del manager.connections[conversation_id]