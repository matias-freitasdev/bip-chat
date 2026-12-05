from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import SQLModel
from sqlalchemy.pool import NullPool

from app.core.config import settings, normalize_database_url

db_url = normalize_database_url(settings.DATABASE_URL)
ECHO_SQL = settings.ECHO_SQL
TESTING = settings.TESTING

# Determine connect_args for SSL (Neon requires SSL)
connect_args = {}
if db_url.startswith("postgresql+asyncpg"):
    connect_args["ssl"] = "require"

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