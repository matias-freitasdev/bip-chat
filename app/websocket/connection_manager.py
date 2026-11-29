from fastapi import WebSocket


class ConnectionManager:
    """Manages active WebSocket connections for real-time messaging."""

    def __init__(self) -> None:
        # connections[conversation_id][user_id] = [list of WebSocket connections]
        self.connections: dict[int, dict[int, list[WebSocket]]] = {}
        # session_tokens[(conversation_id, user_id)] = token version (int)
        # Incremented when a user is kicked/removed from a conversation.
        # Used to invalidate existing WebSocket connections immediately.
        self.session_tokens: dict[tuple[int, int], int] = {}

    def _current_token(self, conversation_id: int, user_id: int) -> int:
        return self.session_tokens.get((conversation_id, user_id), 0)

    async def connect(
        self, conversation_id: int, user_id: int, websocket: WebSocket
    ) -> int:
        """Connect a user to a conversation room.

        Returns the current session token for the (conversation, user) pair.
        The client (or endpoint) should store this token and validate it
        on every message to detect immediate revocation.
        """
        # Ensure conversation level dict exists
        if conversation_id not in self.connections:
            self.connections[conversation_id] = {}

        # Ensure user level list exists
        if user_id not in self.connections[conversation_id]:
            self.connections[conversation_id][user_id] = []

        # Add websocket to the user's connection list
        self.connections[conversation_id][user_id].append(websocket)

        return self._current_token(conversation_id, user_id)

    def is_session_valid(
        self, conversation_id: int, user_id: int, token: int
    ) -> bool:
        """Check whether a WebSocket session token is still valid.

        Returns False if the user was kicked/removed from the conversation
        after the token was issued.
        """
        return self._current_token(conversation_id, user_id) == token

    def disconnect(self, conversation_id: int, user_id: int, websocket: WebSocket) -> None:
        """Disconnect a user from a conversation room."""
        if conversation_id not in self.connections:
            return

        user_connections = self.connections[conversation_id].get(user_id)
        if not user_connections:
            return

        # Remove the specific websocket from the list
        if websocket in user_connections:
            user_connections.remove(websocket)

        # Clean up empty user lists
        if not user_connections:
            del self.connections[conversation_id][user_id]

        # Clean up empty conversation dicts
        if not self.connections[conversation_id]:
            del self.connections[conversation_id]

    def kick_user(self, conversation_id: int, user_id: int) -> None:
        """Immediately invalidate all WebSocket sessions for a user in a conversation.

        Increments the session token so that any existing connection with
        an older token will be rejected on the next message. Also closes
        all open WebSocket connections for that user in that conversation.
        """
        self.session_tokens[(conversation_id, user_id)] = (
            self._current_token(conversation_id, user_id) + 1
        )

        user_connections = self.connections.get(conversation_id, {}).get(user_id, [])
        for websocket in list(user_connections):
            try:
                import asyncio

                asyncio.get_event_loop().create_task(
                    websocket.close(code=1008, reason="removed_from_conversation")
                )
            except Exception:
                pass
            # Remove from the tracking structure
            if websocket in user_connections:
                user_connections.remove(websocket)

        if not user_connections:
            self.conversations_get(conversation_id).pop(user_id, None)
        if not self.conversations_get(conversation_id):
            self.connections.pop(conversation_id, None)

    def conversations_get(self, conversation_id: int) -> dict[int, list[WebSocket]]:
        """Get the user-connections dict for a conversation (or empty dict)."""
        return self.connections.get(conversation_id, {})

    async def broadcast_to_conversation(
        self, conversation_id: int, message: dict, exclude_user_id: int | None = None
    ) -> None:
        """Broadcast a message to all connected participants in a conversation."""
        if conversation_id not in self.connections:
            return

        disconnected: list[WebSocket] = []

        user_connections = self.connections[conversation_id]
        for user_id, connections in user_connections.items():
            for websocket in connections:
                if exclude_user_id is not None and user_id == exclude_user_id:
                    continue
                try:
                    await websocket.send_json(message)
                except Exception:
                    # Mark for cleanup if sending fails
                    disconnected.append(websocket)

        # Clean up disconnected sockets
        for websocket in disconnected:
            # Find which user owns this websocket and remove it properly
            user_connections = self.connections.get(conversation_id, {})
            for uid, conns in user_connections.items():
                if websocket in conns:
                    self.disconnect(conversation_id, uid, websocket)
                    break

    def get_connected_participants(self, conversation_id: int) -> dict[int, list[WebSocket]]:
        """Get all connected participants for a conversation."""
        if conversation_id not in self.connections:
            return {}
        return self.connections[conversation_id]


class NotificationConnectionManager:
    """Manages active WebSocket connections for real-time notifications.

    Keyed by user_id (not conversation_id), since notifications are per-user.
    """

    def __init__(self) -> None:
        # connections[user_id] = [list of WebSocket connections]
        self.connections: dict[int, list[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        """Connect a user to the notification stream."""
        if user_id not in self.connections:
            self.connections[user_id] = []
        self.connections[user_id].append(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        """Disconnect a user from the notification stream."""
        user_connections = self.connections.get(user_id)
        if not user_connections:
            return
        if websocket in user_connections:
            user_connections.remove(websocket)
        if not user_connections:
            del self.connections[user_id]

    async def send_to_user(self, user_id: int, message: dict) -> None:
        """Send a notification to all connected WebSocket clients of a user."""
        user_connections = self.connections.get(user_id)
        if not user_connections:
            return

        disconnected: list[WebSocket] = []
        for websocket in user_connections:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)

        for websocket in disconnected:
            if websocket in self.connections.get(user_id, []):
                self.disconnect(user_id, websocket)


manager = ConnectionManager()
notification_manager = NotificationConnectionManager()