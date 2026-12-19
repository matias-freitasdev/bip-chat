import os
os.environ.setdefault("RATE_LIMIT_LOGIN", "1000")
os.environ.setdefault("RATE_LIMIT_REGISTER", "1000")
os.environ.setdefault("RATE_LIMIT_REFRESH", "1000")
os.environ.setdefault("RATE_LIMIT_INVITE", "1000")
os.environ.setdefault("RATE_LIMIT_OAUTH", "1000")
import sys
import uuid
import asyncio
import socket
import threading
import time
from typing import AsyncGenerator
from urllib.parse import quote_plus

import pytest
import pytest_asyncio
import websockets
import uvicorn
import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy import text
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database.database import get_session
from app.main import app
from app.models.channel import Channel
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.friendship import Friendship
from app.models.group import Group, GroupMember
from app.models.group_invitation import GroupInvitation
from app.models.message import Message
from app.models.notification import Notification
from app.models.oauth_identity import OAuthIdentity
from app.models.user import User


def _build_test_database_url() -> str:
    """Constrói a URL do banco de teste a partir de variáveis de ambiente."""
    user = os.getenv("POSTGRES_USER", "bipchat")
    password = os.getenv("POSTGRES_PASSWORD", "bipchat")
    port = os.getenv("POSTGRES_PORT", "5433")
    test_db = os.getenv("POSTGRES_TEST_DB", "bip_chat_test")
    encoded_password = quote_plus(password)
    return f"postgresql+asyncpg://{user}:{encoded_password}@localhost:{port}/{test_db}"


def _validate_test_database(url: str) -> None:
    """Valida que o banco de teste está correto e não é dev/produção."""
    testing = os.getenv("TESTING")
    if testing != "1":
        print(
            "ERRO: TESTING=1 é obrigatório para executar os testes.",
            file=sys.stderr,
        )
        sys.exit(1)

    if "bip_chat_test" not in url:
        print(
            "ERRO: URL de teste deve conter 'bip_chat_test'.",
            file=sys.stderr,
        )
        sys.exit(1)

    if "bip_chat_dev" in url or "bip_chat_prod" in url:
        print(
            "ERRO: URL não pode apontar para bip_chat_dev ou bip_chat_prod.",
            file=sys.stderr,
        )
        sys.exit(1)


TEST_DATABASE_URL = _build_test_database_url()
_validate_test_database(TEST_DATABASE_URL)

_tables_created = False

# Variáveis globais para o servidor de teste WebSocket (gerenciado por fixture de sessão)
_ws_server = None
_ws_server_thread = None
_ws_server_port = None
_ws_server_engine = None


def _truncate_all_tables_sync(sync_conn):
    """Trunca todas as tabelas respeitando FKs (CASCADE)."""
    table_names = [t.name for t in SQLModel.metadata.sorted_tables]
    if not table_names:
        return
    quoted = ", ".join(f'"{name}"' for name in table_names)
    sync_conn.execute(text(f"TRUNCATE {quoted} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session", autouse=True)
def _ensure_test_tables():
    """Cria todas as tabelas do banco de teste uma única vez no início da sessão."""
    import asyncio as _asyncio

    engine = create_async_engine(TEST_DATABASE_URL)

    async def _create_all():
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    _asyncio.run(_create_all())


@pytest.fixture
async def test_engine():
    """Engine do banco de teste (bip_chat_test), criado por teste.

    create_all é idempotente (CREATE TABLE IF NOT EXISTS), garantindo que as
    tabelas existam mesmo após test_channel_migration.py fazer drop_all.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Sessão com isolamento por teste.

    Trunca todas as tabelas antes de abrir a transação para remover
    dados residuais de testes anteriores (incluindo dados commitados
    explicitamente pelos serviços via session.commit()).
    Ao final do teste, a transação é desfeita (rollback).
    """
    async with test_engine.begin() as conn:
        await conn.run_sync(_truncate_all_tables_sync)

    async with test_engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        yield session
        await trans.rollback()


@pytest.fixture
async def client(test_session):
    """Cliente HTTP que sobrescreve get_session com a sessão de teste."""
    _previous_overrides = dict(app.dependency_overrides)

    async def override_get_session():
        yield test_session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    app.dependency_overrides.update(_previous_overrides)


@pytest.fixture(autouse=True)
async def _ws_isolate():
    """Trunca tabelas e limpa o connection manager antes de cada teste.

    Só faz TRUNCATE se o servidor WebSocket já foi iniciado (_ws_server_port
    não é None). Usa engine temporário com NullPool criado no event loop do
    pytest (o _ws_server_engine foi criado noutro loop e não pode ser reutilizado).
    TRUNCATE é DDL e imediatamente visível a todas as conexões, incluindo as do
    servidor. Limpa o manager (singleton global) para remover conexões stale.
    """
    from app.websocket.connection_manager import manager, notification_manager
    if _ws_server_port is not None:
        engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(_truncate_all_tables_sync)
        except Exception:
            pass
        await engine.dispose()
    manager.connections.clear()
    manager.session_tokens.clear()
    notification_manager.connections.clear()
    try:
        from app.utils.rate_limit import reset_all_rate_limiters
        reset_all_rate_limiters()
    except Exception:
        pass


@pytest.fixture(scope="session")
def ws_server_port():
    """Inicia o servidor uvicorn para testes WebSocket."""
    global _ws_server, _ws_server_thread, _ws_server_port, _ws_server_engine

    import asyncio as _asyncio

    if _ws_server_port is not None and _ws_server is not None:
        return _ws_server_port

    _ws_server_port = None
    _ws_server = None
    _ws_server_thread = None

    async def _prepare_engine():
        engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
        async with engine.begin() as conn:
            await conn.run_sync(_truncate_all_tables_sync)
        await engine.dispose()
        return create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)

    _ws_server_engine = _asyncio.run(_prepare_engine())

    async def override_get_session():
        global _ws_server_engine
        async with AsyncSession(_ws_server_engine, expire_on_commit=False) as session:
            yield session

    from fastapi import FastAPI
    from app.routers.user import router as user_router
    from app.routers.conversation import router as conversation_router
    from app.routers.message import router as message_router
    from app.routers.websocket import router as websocket_router
    from app.routers.friendship import router as friendship_router
    from app.routers.group import router as group_router
    from app.routers.notification import router as notification_router
    from app.routers.group_invitation import router as group_invitation_router
    from app.routers.channel import router as channel_router
    from app.routers.category import router as category_router
    from app.routers.profile import router as profile_router

    ws_app = FastAPI()
    ws_app.include_router(user_router)
    ws_app.include_router(conversation_router)
    ws_app.include_router(message_router)
    ws_app.include_router(websocket_router)
    ws_app.include_router(friendship_router)
    ws_app.include_router(group_router)
    ws_app.include_router(notification_router)
    ws_app.include_router(group_invitation_router)
    ws_app.include_router(channel_router)
    ws_app.include_router(category_router)
    ws_app.include_router(profile_router)
    ws_app.dependency_overrides[get_session] = override_get_session

    port = _find_free_port()
    config = uvicorn.Config(ws_app, host="127.0.0.1", port=port, log_level="error")
    _ws_server = uvicorn.Server(config)
    _ws_server_thread = threading.Thread(target=_run_server_in_thread, args=(_ws_server,))
    _ws_server_thread.daemon = True
    _ws_server_thread.start()

    deadline = time.time() + 20
    while not _ws_server.started:
        if time.time() > deadline:
            _ws_server.should_exit = True
            _ws_server.force_exit = True
            _ws_server_thread.join(timeout=10)
            raise RuntimeError("Server failed to start")
        time.sleep(0.01)

    _ws_server_port = port
    return port


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    """Parar o servidor WebSocket ao final de toda a suíte pytest."""
    global _ws_server, _ws_server_thread, _ws_server_engine
    if _ws_server:
        try:
            _ws_server.should_exit = True
            _ws_server.force_exit = True
            if _ws_server_thread:
                _ws_server_thread.join(timeout=10)
        except RuntimeError:
            pass
        _ws_server = None
        _ws_server_thread = None
    if _ws_server_engine is not None:
        try:
            import asyncio as _asyncio

            _asyncio.run(_ws_server_engine.dispose())
        except Exception:
            pass
        _ws_server_engine = None


def unique_email(base: str) -> str:
    """Gera um e-mail único para evitar conflitos entre testes."""
    return f"{base}_{uuid.uuid4().hex[:8]}@test.com"


def ws_ticket(base_url: str, token: str) -> str:
    """Obtém um ticket efêmero de WebSocket para um access token."""
    resp = httpx.post(
        f"{base_url}/ws/tickets",
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["ticket"]


def unique_username(base: str) -> str:
    """Gera um username único para evitar conflitos entre testes."""
    return f"{base}_{uuid.uuid4().hex[:8]}"


def _find_free_port() -> int:
    """Encontra uma porta TCP livre no localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run_server_in_thread(server):
    """Run uvicorn server in a separate thread with its own event loop."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(server.serve())
    finally:
        loop.close()
