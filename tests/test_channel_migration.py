import pytest
import subprocess
import os
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

from tests.conftest import TEST_DATABASE_URL

pytestmark = pytest.mark.asyncio


def _run_alembic(command_args: list[str], check: bool = False):
    """Executa o Alembic como subprocess (evita conflito de event loop)."""
    env = os.environ.copy()
    env["DATABASE_URL"] = TEST_DATABASE_URL
    full_args = ["alembic", "-x", f"dburl={TEST_DATABASE_URL}"] + command_args
    result = subprocess.run(
        full_args,
        capture_output=True,
        text=True,
        env=env,
        cwd="/home/matias/Projetos/bip-chat",
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"Alembic {' '.join(command_args)} falhou: {result.stderr}")
    return result


async def _drop_all_tables_and_stamp_base():
    """Remove todas as tabelas do SQLModel e define revisão base no Alembic.

    Garante um estado completamente limpo antes de cada teste de migration,
    evitando deadlock causado por tabelas residuais (ex: channels criada
    pelo clean_test_database via create_all).
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()
    # Marcar revisão base no Alembic para que upgrade funcione corretamente
    _run_alembic(["stamp", "base"])


async def _exec_sql(sql: str, params: dict = None):
    """Executa SQL bruto no banco de teste."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.execute(text(sql), params or {})
        await conn.commit()
    await engine.dispose()


async def _query_sql(sql: str, params: dict = None):
    """Executa uma query e retorna os resultados."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        result = await conn.execute(text(sql), params or {})
        rows = result.fetchall()
    await engine.dispose()
    return rows


@pytest.fixture(autouse=True)
async def clean_db_before_each_test():
    """Garante isolamento: drop_all + stamp base antes e depois de cada teste."""
    await _drop_all_tables_and_stamp_base()
    yield
    await _drop_all_tables_and_stamp_base()
    # Resetar flag global para que test_engine recrie as tabelas no próximo teste
    import tests.conftest as _conftest
    _conftest._tables_created = False


class TestChannelMigration:
    """Testa a migration da tabela channels."""

    async def test_migration_upgrade_head(self):
        """Alembic upgrade head deve criar a tabela channels sem erros."""
        result = _run_alembic(["upgrade", "head"])
        assert result.returncode == 0, f"Alembic upgrade falhou: {result.stderr}"

        rows = await _query_sql("""
            SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'channels'
        """)
        assert rows[0][0] == 1

    async def test_migration_creates_channels_columns(self):
        """A tabela channels deve ter todas as colunas esperadas."""
        _run_alembic(["upgrade", "head"])

        rows = await _query_sql("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name = 'channels'
            ORDER BY ordinal_position
        """)
        column_names = {row[0] for row in rows}
        expected = {"id", "group_id", "conversation_id", "name", "topic", "created_by", "created_at", "is_default"}
        assert expected.issubset(column_names)

    async def test_migration_creates_constraints(self):
        """A tabela channels deve ter FKs e unique constraints."""
        _run_alembic(["upgrade", "head"])

        rows = await _query_sql("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'channels'::regclass
        """)
        constraint_names = {row[0] for row in rows}
        assert "uq_channel_group_name" in constraint_names
        assert "uq_channel_conversation_id" in constraint_names

        fk_rows = await _query_sql("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'channels'::regclass AND contype = 'f'
        """)
        assert len(fk_rows) >= 3

        fk_defs = await _query_sql("""
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'channels'::regclass AND contype = 'f'
        """)
        fk_def_text = " ".join(row[0] for row in fk_defs)
        assert "groups" in fk_def_text
        assert "conversations" in fk_def_text
        assert "users" in fk_def_text

    async def test_migration_creates_indexes(self):
        """A tabela channels deve ter índices."""
        _run_alembic(["upgrade", "head"])

        rows = await _query_sql("""
            SELECT indexname FROM pg_indexes WHERE tablename = 'channels'
        """)
        index_names = {row[0] for row in rows}
        assert "ix_channels_group_id" in index_names
        assert "ix_channels_conversation_id" in index_names

    async def test_migration_backfill_group_with_conversation(self):
        """Grupo com Conversation existente recebe canal geral reutilizando a conversa."""
        _run_alembic(["upgrade", "9c0d1e2f3a4b"])

        await _exec_sql("""
            INSERT INTO users (id, username, email, hash_password, created_at, password_version)
            VALUES (1, 'user_bf', 'bf@test.com', 'hash', CURRENT_TIMESTAMP, 0)
        """)
        await _exec_sql("""
            INSERT INTO groups (id, name, owner_id, description, image_url, created_at, updated_at)
            VALUES (gen_random_uuid(), 'Grupo BF', 1, NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING id
        """)
        rows = await _query_sql("SELECT id FROM groups WHERE name = 'Grupo BF'")
        group_id = str(rows[0][0])

        await _exec_sql("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
            RETURNING id
        """, {"group_id": group_id})
        rows = await _query_sql("SELECT id FROM conversations WHERE group_id = :group_id", {"group_id": group_id})
        conv_id = int(rows[0][0])

        await _exec_sql("""
            INSERT INTO messages (id, sender_id, conversation_id, content, created_at)
            VALUES (DEFAULT, 1, :conv_id, 'Mensagem antiga', CURRENT_TIMESTAMP)
        """, {"conv_id": conv_id})

        result = _run_alembic(["upgrade", "a1b2c3d4e5f6_add_channels_table"])
        assert result.returncode == 0, f"Alembic upgrade channels falhou: {result.stderr}"

        rows = await _query_sql("""
            SELECT c.name, c.is_default, c.conversation_id
            FROM channels c WHERE c.group_id = :group_id
        """, {"group_id": group_id})
        assert len(rows) == 1
        assert rows[0][0] == "geral"
        assert rows[0][1] is True
        assert rows[0][2] == conv_id

        rows = await _query_sql("""
            SELECT COUNT(*) FROM messages WHERE conversation_id = :conv_id
        """, {"conv_id": conv_id})
        assert rows[0][0] == 1

    async def test_migration_group_without_conversation(self):
        """Grupo sem Conversation recebe nova Conversation + canal geral."""
        _run_alembic(["upgrade", "9c0d1e2f3a4b"])

        await _exec_sql("""
            INSERT INTO users (id, username, email, hash_password, created_at, password_version)
            VALUES (2, 'user_nc', 'nc@test.com', 'hash', CURRENT_TIMESTAMP, 0)
        """)
        await _exec_sql("""
            INSERT INTO groups (id, name, owner_id, description, image_url, created_at, updated_at)
            VALUES (gen_random_uuid(), 'Grupo NC', 2, NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING id
        """)
        rows = await _query_sql("SELECT id FROM groups WHERE name = 'Grupo NC'")
        group_id = str(rows[0][0])

        result = _run_alembic(["upgrade", "a1b2c3d4e5f6_add_channels_table"])
        assert result.returncode == 0

        rows = await _query_sql("""
            SELECT COUNT(*) FROM conversations WHERE group_id = :group_id
        """, {"group_id": group_id})
        assert rows[0][0] == 1

        rows = await _query_sql("""
            SELECT c.name, c.is_default FROM channels c WHERE c.group_id = :group_id
        """, {"group_id": group_id})
        assert len(rows) == 1
        assert rows[0][0] == "geral"
        assert rows[0][1] is True

    async def test_migration_backfill_syncs_participants(self):
        """Grupo com Conversation existente: GroupMembers devem ser sincronizados como ConversationParticipants."""
        _run_alembic(["upgrade", "9c0d1e2f3a4b"])

        # Owner e dois membros
        await _exec_sql("""
            INSERT INTO users (id, username, email, hash_password, created_at, password_version)
            VALUES (10, 'owner_sync', 'owner_sync@test.com', 'hash', CURRENT_TIMESTAMP, 0),
                   (11, 'member_sync_a', 'member_sync_a@test.com', 'hash', CURRENT_TIMESTAMP, 0),
                   (12, 'member_sync_b', 'member_sync_b@test.com', 'hash', CURRENT_TIMESTAMP, 0)
        """)

        await _exec_sql("""
            INSERT INTO groups (id, name, owner_id, description, image_url, created_at, updated_at)
            VALUES (gen_random_uuid(), 'Grupo Sync', 10, NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING id
        """)
        rows = await _query_sql("SELECT id FROM groups WHERE name = 'Grupo Sync'")
        group_id = str(rows[0][0])

        # Owner e membros como GroupMember
        await _exec_sql("""
            INSERT INTO group_members (id, group_id, user_id, role, joined_at)
            VALUES (gen_random_uuid(), :group_id, 10, 'OWNER', CURRENT_TIMESTAMP),
                   (gen_random_uuid(), :group_id, 11, 'MEMBER', CURRENT_TIMESTAMP),
                   (gen_random_uuid(), :group_id, 12, 'MEMBER', CURRENT_TIMESTAMP)
        """, {"group_id": group_id})

        # Conversation existente (apenas o owner como participant inicialmente)
        await _exec_sql("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
            RETURNING id
        """, {"group_id": group_id})
        rows = await _query_sql("SELECT id FROM conversations WHERE group_id = :group_id", {"group_id": group_id})
        conv_id = int(rows[0][0])

        # Apenas o owner é participant inicialmente
        await _exec_sql("""
            INSERT INTO conversation_participants (user_id, conversation_id, joined_at)
            VALUES (10, :conv_id, CURRENT_TIMESTAMP)
        """, {"conv_id": conv_id})

        result = _run_alembic(["upgrade", "a1b2c3d4e5f6_add_channels_table"])
        assert result.returncode == 0, f"Alembic upgrade channels falhou: {result.stderr}"

        # Verificar que os 3 usuários são participantes da conversa após a migration
        rows = await _query_sql("""
            SELECT user_id FROM conversation_participants WHERE conversation_id = :conv_id ORDER BY user_id
        """, {"conv_id": conv_id})
        participant_ids = {row[0] for row in rows}
        assert participant_ids == {10, 11, 12}, f"Esperado {{10, 11, 12}}, obtido {participant_ids}"

    async def test_migration_group_with_multiple_conversations_fails(self):
        """Grupo com múltiplas Conversations deve fazer a migration falhar com erro claro e sem alterar dados."""
        _run_alembic(["upgrade", "9c0d1e2f3a4b"])

        await _exec_sql("""
            INSERT INTO users (id, username, email, hash_password, created_at, password_version)
            VALUES (30, 'user_multi', 'multi@test.com', 'hash', CURRENT_TIMESTAMP, 0)
        """)
        await _exec_sql("""
            INSERT INTO groups (id, name, owner_id, description, image_url, created_at, updated_at)
            VALUES (gen_random_uuid(), 'Grupo Multi Conv', 30, NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING id
        """)
        rows = await _query_sql("SELECT id FROM groups WHERE name = 'Grupo Multi Conv'")
        group_id = str(rows[0][0])

        # Criar duas Conversations para o mesmo grupo
        await _exec_sql("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
        """, {"group_id": group_id})
        await _exec_sql("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
        """, {"group_id": group_id})

        # Inserir uma mensagem em uma das conversations para verificar preservação
        rows = await _query_sql("SELECT id FROM conversations WHERE group_id = :group_id ORDER BY id LIMIT 1", {"group_id": group_id})
        conv_id_1 = int(rows[0][0])
        await _exec_sql("""
            INSERT INTO messages (id, sender_id, conversation_id, content, created_at)
            VALUES (DEFAULT, 30, :conv_id, 'Mensagem para preservar', CURRENT_TIMESTAMP)
        """, {"conv_id": conv_id_1})

        # A migration deve falhar
        result = _run_alembic(["upgrade", "a1b2c3d4e5f6_add_channels_table"])
        assert result.returncode != 0, "Migration deveria falhar para grupo com múltiplas conversations"
        error_text = result.stderr.lower()
        assert "múltiplas conversations" in error_text or "multiple conversations" in error_text

        # Verificar que nenhuma tabela channels foi criada (rollback)
        rows = await _query_sql("""
            SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'channels'
        """)
        assert rows[0][0] == 0, "Tabela channels não deveria existir após falha da migration"

        # Verificar que a mensagem foi preservada
        rows = await _query_sql("""
            SELECT COUNT(*) FROM messages WHERE conversation_id = :conv_id
        """, {"conv_id": conv_id_1})
        assert rows[0][0] == 1, "Mensagem deveria ser preservada"

        # Verificar que as conversations continuam existindo
        rows = await _query_sql("""
            SELECT COUNT(*) FROM conversations WHERE group_id = :group_id
        """, {"group_id": group_id})
        assert rows[0][0] == 2


    async def test_downgrade_preserves_data(self):
        """Downgrade remove apenas a tabela channels, preservando dados."""
        _run_alembic(["upgrade", "head"])

        await _exec_sql("""
            INSERT INTO users (id, username, email, hash_password, created_at, password_version)
            VALUES (3, 'user_dg', 'dg@test.com', 'hash', CURRENT_TIMESTAMP, 0)
        """)
        await _exec_sql("""
            INSERT INTO groups (id, name, owner_id, description, image_url, created_at, updated_at)
            VALUES (gen_random_uuid(), 'Grupo DG', 3, NULL, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING id
        """)
        rows = await _query_sql("SELECT id FROM groups WHERE name = 'Grupo DG'")
        group_id = str(rows[0][0])
        await _exec_sql("""
            INSERT INTO conversations (id, created_at, group_id)
            VALUES (DEFAULT, CURRENT_TIMESTAMP, :group_id)
            RETURNING id
        """, {"group_id": group_id})
        rows = await _query_sql("SELECT id FROM conversations WHERE group_id = :group_id", {"group_id": group_id})
        conv_id = rows[0][0]
        await _exec_sql("""
            INSERT INTO messages (id, sender_id, conversation_id, content, created_at)
            VALUES (DEFAULT, 3, :conv_id, 'Mensagem DG', CURRENT_TIMESTAMP)
        """, {"conv_id": conv_id})

        result = _run_alembic(["downgrade", "9c0d1e2f3a4b"])
        assert result.returncode == 0, f"Alembic downgrade falhou: {result.stderr}"

        rows = await _query_sql("""
            SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'channels'
        """)
        assert rows[0][0] == 0

        rows = await _query_sql("""
            SELECT COUNT(*) FROM conversations WHERE id = :conv_id
        """, {"conv_id": conv_id})
        assert rows[0][0] == 1

        rows = await _query_sql("""
            SELECT COUNT(*) FROM messages WHERE conversation_id = :conv_id
        """, {"conv_id": conv_id})
        assert rows[0][0] == 1

    async def test_migration_empty_database(self):
        """Migration em banco vazio não deve falhar."""
        result = _run_alembic(["upgrade", "head"])
        assert result.returncode == 0, f"Alembic upgrade falhou: {result.stderr}"

        rows = await _query_sql("""
            SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'channels'
        """)
        assert rows[0][0] == 1
