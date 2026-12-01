from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import SQLModel
from sqlalchemy.pool import NullPool
from dotenv import load_dotenv
import os

load_dotenv()

db_url = os.getenv("DATABASE_URL")
ECHO_SQL = os.getenv("ECHO_SQL", "False").lower() in ("true", "1", "yes")
TESTING = os.getenv("TESTING", "").lower() in ("true", "1", "yes")

_engine_kwargs = {"echo": ECHO_SQL, "pool_pre_ping": True}
if TESTING:
    # NullPool evita conexões persistentes no pool que podem causar
    # "Event loop is closed" no teardown do TestClient (Starlette/anyio)
    _engine_kwargs["poolclass"] = NullPool
else:
    # Pool maior para produção/dev: evita exaustão de conexões quando o
    # frontend faz várias requisições concorrentes (mensagens, categorias,
    # canais, perfil, etc.) após carregar a página.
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