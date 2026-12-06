import os
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import SQLModel
from sqlalchemy.pool import NullPool

from app.core.config import settings, normalize_database_url

db_url = normalize_database_url(settings.DATABASE_URL)
ECHO_SQL = settings.ECHO_SQL
TESTING = settings.TESTING

# Determine connect_args for SSL.
# Postgres gerenciado (Render/Neon) exige SSL; Postgres local do docker-compose
# não tem SSL configurado. DATABASE_SSL permite forçar "require" ou "disable".
connect_args = {}
if db_url.startswith("postgresql+asyncpg"):
    host = (urlparse(db_url).hostname or "").lower()
    ssl_setting = os.getenv("DATABASE_SSL", "").strip().lower()
    if ssl_setting in ("require", "true", "1", "yes"):
        connect_args["ssl"] = "require"
    elif ssl_setting in ("disable", "false", "0", "no"):
        connect_args["ssl"] = False
    else:
        connect_args["ssl"] = False if host in ("localhost", "127.0.0.1", "::1") else "require"

_engine_kwargs = {"echo": ECHO_SQL, "pool_pre_ping": True, "connect_args": connect_args}
if TESTING:
    _engine_kwargs["poolclass"] = NullPool
else:
    _engine_kwargs["pool_size"] = 20
    _engine_kwargs["max_overflow"] = 30

engine = create_async_engine(db_url, **_engine_kwargs)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)


async def get_session():
    async with SessionLocal() as session:
        yield session


async def create_db():
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)