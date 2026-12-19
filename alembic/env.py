import asyncio
import os
from logging.config import fileConfig
from urllib.parse import quote_plus

from sqlalchemy import engine_from_config, pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
from sqlmodel import SQLModel

# Import all models to ensure they're registered with SQLModel.metadata
from app.models.user import User  # noqa: F401
from app.models.conversation import Conversation  # noqa: F401
from app.models.conversation_participant import ConversationParticipant  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.models.friendship import Friendship  # noqa: F401
from app.models.group import Group  # noqa: F401
from app.models.group import GroupMember  # noqa: F401
from app.models.group import GroupRole  # noqa: F401
from app.models.group import GroupMemberRole  # noqa: F401
from app.models.group_invitation import GroupInvitation  # noqa: F401
from app.models.channel import Channel  # noqa: F401
from app.models.channel import ChannelCategory  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.oauth_identity import OAuthIdentity  # noqa: F401

target_metadata = SQLModel.metadata


def _encode_database_url(url: str) -> str:
    """URL-encode a senha em uma DATABASE_URL se houver caracteres especiais.

    Evita problemas com senhas contendo @, :, /, etc. que quebram a string de conexão.
    """
    if "://" not in url or "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    auth, hostpart = rest.split("@", 1)
    if ":" in auth:
        user, password = auth.split(":", 1)
        encoded_password = quote_plus(password)
        return f"{scheme}://{user}:{encoded_password}@{hostpart}"
    return url


def _get_database_url() -> str:
    """Obtém a DATABASE_URL da variável de ambiente/.env, com fallback para o ini."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    from app.core.config import settings, normalize_database_url

    url = settings.database_url_normalized
    if url:
        return url
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return normalize_database_url(env_url)
    ini_url = config.get_main_option("sqlalchemy.url")
    is_dev = os.getenv("ENV", "").lower() == "development"
    if is_dev and ini_url and ini_url.startswith("sqlite"):
        return ini_url
    raise RuntimeError(
        "DATABASE_URL não está definida. Em produção (ENV != development), "
        "configure DATABASE_URL antes de executar as migrations. "
        "Fallback para SQLite não é permitido."
    )


# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = _get_database_url()
    url = _encode_database_url(url)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_migrations(connection):
    """Execute migrations within a sync context."""
    context.configure(
        connection=connection, target_metadata=target_metadata
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online_async() -> None:
    """Run migrations in 'online' mode with async engine.

    Supports async SQLAlchemy URLs (e.g. sqlite+aiosqlite:///...).
    """
    url = _get_database_url()
    # Suporte a substituição via -x dburl=... na linha de comando
    db_url_override = context.get_x_argument(as_dictionary=True).get("dburl")
    if db_url_override:
        url = db_url_override
    url = _encode_database_url(url)
    is_async = "+aiosqlite" in url or "+asyncpg" in url or "+mysql+asyncmy" in url

    if is_async:
        kwargs = {"poolclass": pool.NullPool}
        if "+asyncpg" in url:
            # Em produção (Render/Postgres gerenciado) o SSL é obrigatório.
            # Localmente (docker-compose) o Postgres não tem SSL configurado.
            # DATABASE_SSL pode forçar "require" ou "disable" explicitamente.
            from urllib.parse import urlparse

            host = (urlparse(url).hostname or "").lower()
            ssl_setting = os.getenv("DATABASE_SSL", "").strip().lower()
            if ssl_setting in ("require", "true", "1", "yes"):
                ssl_mode = "require"
            elif ssl_setting in ("disable", "false", "0", "no"):
                ssl_mode = False
            else:
                ssl_mode = False if host in ("localhost", "127.0.0.1", "::1") else "require"
            kwargs["connect_args"] = {"ssl": ssl_mode}
        connectable = create_async_engine(url, **kwargs)
        async with connectable.connect() as connection:
            await connection.run_sync(do_migrations)
        await connectable.dispose()
    else:
        configuration = config.get_section(config.config_ini_section, {})
        connectable = engine_from_config(
            configuration,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )

        with connectable.connect() as connection:
            do_migrations(connection)


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    asyncio.run(run_migrations_online_async())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
