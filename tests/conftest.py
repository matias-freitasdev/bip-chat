import os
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
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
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
    """Valida que o banco de teste está correto e não é dev/produção.

    Interrompe a execução se:
    - TESTING não estiver definido como "1"
    - A URL não conter "bip_chat_test"
    - A URL conter "bip_chat_dev" ou "bip_chat_prod"
    """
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
_ws_previous_overrides = None


@pytest.fixture(scope="session", autouse=True)
def clean_test_database():
    """Limpa todas as tabelas do banco de teste antes de cada suíte.

    Garante isolamento entre execuções da suíte de testes, removendo
    dados residuais de execuções anteriores que poderiam afetar
    testes de idempotência (ex: notificações com event_source_id fixo).
    """
    import asyncio as _asyncio
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(TEST_DATABASE_URL)

    async def _drop_and_create():
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.drop_all)
            await conn.run_sync(SQLModel.metadata.create_all)

    _asyncio.run(_drop_and_create())
    _asyncio.run(engine.dispose())


@pytest.fixture
async def test_engine():
    """Engine do banco de teste (bip_chat_test), criado por teste.

    Cada teste recebe seu próprio engine, evitando problemas de event loop
    com asyncpg quando cada teste roda em um loop diferente (asyncio_mode=auto).
    As tabelas são criadas apenas uma vez (checkfirst do create_all).
    """
    global _tables_created
    engine = create_async_engine(TEST_DATABASE_URL)
    if not _tables_created:
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        _tables_created = True
    yield engine
    await engine.dispose()


@pytest.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Sessão com isolamento por teste.

    Cada teste recebe uma nova conexão com transação própria.
    Ao final do teste, a transação é desfeita (rollback), desfazendo
    alterações não commitadas. Dados commitados durante o teste podem
    persistir, mas testes usam identificadores únicos (UUID) para evitar
    conflitos entre si.
    """
    async with test_engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        yield session
        await trans.rollback()


@pytest.fixture
async def client(test_session):
    """Cliente HTTP que sobrescreve get_session com a sessão de teste.

    Salva e restaura as dependency overrides existentes para não remover
    overrides configuradas por outros fixtures (ex: ws_server_port),
    evitando conflitos de estado compartilhado entre testes.
    """
    _previous_overrides = dict(app.dependency_overrides)

    async def override_get_session():
        yield test_session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    app.dependency_overrides.update(_previous_overrides)


@pytest.fixture(scope="session")
def ws_server_port():
    """Inicia o servidor uvicorn para testes WebSocket.

    Fornece a porta do servidor para todos os testes WebSocket.
    Verifica se o servidor já está ativo antes de iniciar um novo,
    evitando conflitos quando múltiplos arquivos de teste são executados
    na mesma suíte pytest.
    """
    global _ws_server, _ws_server_thread, _ws_server_port, _ws_server_engine

    # Se já temos uma porta cacheada, verificar se o servidor ainda responde
    if _ws_server_port is not None and _ws_server is not None:
        if _ws_server.started:
            yield _ws_server_port
            return

    # Servidor não está ativo ou não há porta cacheada: iniciar um novo
    _ws_server_port = None
    _ws_server = None
    _ws_server_thread = None

    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    _ws_server_engine = engine

    async def override_get_session():
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    # Salvar overrides existentes para restaurar no encerramento da sessão
    _ws_previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_session] = override_get_session

    port = _find_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    _ws_server = uvicorn.Server(config)
    _ws_server_thread = threading.Thread(target=_run_server_in_thread, args=(_ws_server,))
    _ws_server_thread.daemon = True
    _ws_server_thread.start()

    # Wait for server to start
    deadline = time.time() + 20
    while not _ws_server.started:
        if time.time() > deadline:
            _ws_server.should_exit = True
            _ws_server.force_exit = True
            _ws_server_thread.join(timeout=10)
            raise RuntimeError("Server failed to start")
        time.sleep(0.01)

    _ws_server_port = port
    yield port


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    """Parar o servidor WebSocket ao final de toda a suíte pytest."""
    global _ws_server, _ws_server_thread, _ws_server_engine, _ws_previous_overrides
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
    # Restaurar dependency overrides anteriores para evitar vazamento de estado
    if _ws_previous_overrides is not None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(_ws_previous_overrides)
        _ws_previous_overrides = None


def unique_email(base: str) -> str:
    """Gera um e-mail único para evitar conflitos entre testes."""
    return f"{base}_{uuid.uuid4().hex[:8]}@test.com"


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
