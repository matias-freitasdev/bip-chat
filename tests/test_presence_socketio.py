import pytest
from app.websocket.presence import PresenceManager, ConnectionInfo
import uuid

@pytest.mark.asyncio
async def test_presence_multi_connection():
    pm = PresenceManager()
    cid1 = str(uuid.uuid4())
    cid2 = str(uuid.uuid4())
    await pm.register(ConnectionInfo(connection_id=cid1, user_id=1, ws_type="notification", conversation_id=None, websocket=None))
    await pm.register(ConnectionInfo(connection_id=cid2, user_id=1, ws_type="notification", conversation_id=None, websocket=None))
    assert pm.is_online(1)
    await pm.unregister(cid1)
    assert pm.is_online(1)
    await pm.unregister(cid2)
    assert not pm.is_online(1)

@pytest.mark.asyncio
async def test_presence_duplicate_unregister_safe():
    pm = PresenceManager()
    cid = str(uuid.uuid4())
    await pm.register(ConnectionInfo(connection_id=cid, user_id=2, ws_type="notification", conversation_id=None, websocket=None))
    await pm.unregister(cid)
    await pm.unregister(cid)
    assert not pm.is_online(2)