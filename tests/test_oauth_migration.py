"""Testes da migration de oauth_identities e ampliação de users.email."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

from tests.conftest import TEST_DATABASE_URL

pytestmark = pytest.mark.asyncio

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_alembic(command_args: list[str], check: bool = False):
    env = os.environ.copy()
    env["DATABASE_URL"] = TEST_DATABASE_URL
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"dburl={TEST_DATABASE_URL}"] + command_args,
        capture_output=True,
        text=True,
        env=env,
        cwd=PROJECT_ROOT,
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"Alembic {' '.join(command_args)} falhou: {result.stderr}")
    return result


async def _drop_all_tables_and_stamp_base():
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()
    _run_alembic(["stamp", "base"])


async def _query_sql(sql: str, params: dict | None = None):
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        result = await conn.execute(text(sql), params or {})
        rows = result.fetchall()
    await engine.dispose()
    return rows


@pytest.fixture(autouse=True)
async def clean_db_before_each_test():
    await _drop_all_tables_and_stamp_base()
    yield
    await _drop_all_tables_and_stamp_base()
    import tests.conftest as _conftest
    _conftest._tables_created = False


class TestOAuthIdentityMigration:
    async def test_upgrade_creates_oauth_identities_and_widens_email(self):
        result = _run_alembic(["upgrade", "head"])
        assert result.returncode == 0, f"Alembic upgrade falhou: {result.stderr}"

        rows = await _query_sql("""
            SELECT column_name, character_maximum_length, is_nullable
            FROM information_schema.columns
            WHERE table_name = 'oauth_identities'
            ORDER BY ordinal_position
        """)
        columns = {row[0]: (row[1], row[2]) for row in rows}
        assert columns == {
            "id": (None, "NO"),
            "user_id": (None, "NO"),
            "provider": (50, "NO"),
            "provider_subject": (255, "NO"),
            "provider_email": (254, "YES"),
            "created_at": (None, "NO"),
        }

        email_rows = await _query_sql("""
            SELECT character_maximum_length
            FROM information_schema.columns
            WHERE table_name = 'users' AND column_name = 'email'
        """)
        assert email_rows[0][0] == 254

        constraints = await _query_sql("""
            SELECT conname, contype::text FROM pg_constraint
            WHERE conrelid = 'oauth_identities'::regclass
        """)
        by_name = {row[0]: row[1] for row in constraints}
        assert by_name["uq_oauth_identities_provider_subject"] == "u"
        assert by_name["uq_oauth_identities_user_provider"] == "u"
        fk_rows = await _query_sql("""
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'oauth_identities'::regclass AND contype = 'f'
        """)
        assert len(fk_rows) == 1
        fk_def = fk_rows[0][0]
        assert "users(id)" in fk_def
        assert "ON DELETE CASCADE" in fk_def

        indexes = await _query_sql("""
            SELECT indexname FROM pg_indexes WHERE tablename = 'oauth_identities'
        """)
        assert "ix_oauth_identities_user_id" in {row[0] for row in indexes}

    async def test_downgrade_removes_oauth_identities_and_restores_email_width(self):
        assert _run_alembic(["upgrade", "head"]).returncode == 0
        result = _run_alembic(["downgrade", "k7l8m9n0p1q2"])
        assert result.returncode == 0, result.stderr

        tables = await _query_sql("""
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name = 'oauth_identities'
        """)
        assert tables[0][0] == 0
        email_rows = await _query_sql("""
            SELECT character_maximum_length
            FROM information_schema.columns
            WHERE table_name = 'users' AND column_name = 'email'
        """)
        assert email_rows[0][0] == 80
