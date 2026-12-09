import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Awaitable, Callable

from fastapi import WebSocket


@dataclass
class ConnectionInfo:
    connection_id: str
    user_id: int
    ws_type: str  # "conversation" | "notification"
    conversation_id: int | None
    websocket: WebSocket
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_heartbeat: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    alive: bool = True


class PresenceManager:
    def __init__(self) -> None:
        # user_id -> {connection_id -> ConnectionInfo}
        self._connections: dict[int, dict[str, ConnectionInfo]] = {}
        # connection_id -> (user_id, ws_type)
        self._index: dict[str, tuple[int, str]] = {}
        self._broadcast_callback: Callable[[dict], Awaitable[None]] | None = None

    def set_broadcast_callback(self, cb: Callable[[dict], Awaitable[None]]) -> None:
        self._broadcast_callback = cb

    async def register(self, info: ConnectionInfo) -> None:
        import logging

        user_id = info.user_id
        was_online = self.is_online(user_id)

        if user_id not in self._connections:
            self._connections[user_id] = {}
        self._connections[user_id][info.connection_id] = info
        self._index[info.connection_id] = (user_id, info.ws_type)

        if not was_online and self.is_online(user_id):
            # Broadcast to others (exclude self by not sending to own connections)
            await self._broadcast(
                {
                    "type": "presence:update",
                    "data": {"user_id": user_id, "status": "online"},
                }
            )

    async def unregister(self, connection_id: str) -> None:
        import logging

        entry = self._index.pop(connection_id, None)
        if entry is None:
            return
        user_id, _ = entry
        conns = self._connections.get(user_id, {})
        conns.pop(connection_id, None)
        if not conns:
            self._connections.pop(user_id, None)
            await self._broadcast(
                {
                    "type": "presence:update",
                    "data": {"user_id": user_id, "status": "offline"},
                }
            )

    def is_online(self, user_id: int) -> bool:
        return user_id in self._connections and len(self._connections[user_id]) > 0

    def has_connection_type(self, user_id: int, ws_type: str) -> bool:
        conns = self._connections.get(user_id, {})
        return any(c.ws_type == ws_type for c in conns.values())

    def get_online_user_ids(self) -> list[int]:
        return list(self._connections.keys())

    def get_connection(self, connection_id: str) -> ConnectionInfo | None:
        entry = self._index.get(connection_id)
        if entry is None:
            return None
        user_id, _ = entry
        return self._connections.get(user_id, {}).get(connection_id)

    def update_heartbeat(self, connection_id: str) -> None:
        info = self.get_connection(connection_id)
        if info is not None:
            info.last_heartbeat = datetime.now(timezone.utc)

    async def cleanup_stale(self, timeout_seconds: int = 60) -> None:
        """Encerra apenas conexões WebSocket realmente ociosas.

        Conexões sem websocket associado (ex.: Socket.IO) são gerenciadas pelo
        próprio ciclo de vida connect/disconnect e não expiram por tempo.
        """
        now = datetime.now(timezone.utc)
        stale: list[str] = []

        for conns in list(self._connections.values()):
            for cid, info in list(conns.items()):
                if info.websocket is None:
                    continue
                elapsed = (now - info.last_heartbeat).total_seconds()

                if elapsed > timeout_seconds:
                    info.alive = False
                    stale.append(cid)

        for cid in stale:
            info = self.get_connection(cid)

            if info is not None and info.websocket is not None:
                try:
                    await info.websocket.close(
                        code=1001,
                        reason="heartbeat_timeout",
                    )
                except Exception:
                    pass

            await self.unregister(cid)

    def get_connections_for_user(self, user_id: int) -> dict[str, ConnectionInfo]:
        return self._connections.get(user_id, {})

    async def _broadcast(self, message: dict) -> None:
        if self._broadcast_callback is not None:
            try:
                await self._broadcast_callback(message)
            except Exception:
                pass


presence_manager = PresenceManager()
