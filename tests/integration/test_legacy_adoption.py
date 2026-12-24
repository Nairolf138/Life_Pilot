import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
import pytest
from app.db.migrate import migrate

REPO = Path(__file__).resolve().parents[2]
ADOPT = (REPO / "scripts/adopt_legacy_migrations.sh").read_bytes()
SQL = REPO / "database"
FINANCIAL_ROWS = """
    SELECT t.*, a.balance_current, u.ignored_document_category_ids
    FROM transactions AS t
    JOIN accounts AS a ON a.id = t.account_id
    JOIN users AS u ON u.id = t.user_id
"""
ASSURANCES = "SELECT * FROM categories WHERE name = 'Assurances'"


@asynccontextmanager
async def connect(url):
    connection = await asyncpg.connect(url.render_as_string(hide_password=False))
    try:
        yield connection
    finally:
        await connection.close()


@pytest.fixture
def postgres_cli(isolated_database):
    container = os.getenv("TEST_POSTGRES_CONTAINER")
    if not container and not all(
        shutil.which(x) for x in ("pg_dump", "pg_restore", "psql")
    ):
        pytest.skip("Clients PostgreSQL absents. Utilisez TEST_POSTGRES_CONTAINER.")

    def run(*command, input_data=None, check=True):
        url = isolated_database
        if container:
            command = (
                "docker",
                "exec",
                "-i",
                "-e",
                f"PGUSER={url.username}",
                container,
                *command,
            )
            env = None
        else:
            env = os.environ | {
                "PGHOST": url.host,
                "PGPORT": str(url.port or 5432),
                "PGUSER": url.username,
                "PGPASSWORD": url.password or "",
            }
        return subprocess.run(
            command,
            input=input_data,
            capture_output=True,
            check=check,
            env=env,
        )

    return run


@pytest.fixture
def historical_sql(tmp_path):
    scripts = tmp_path / "database"
    shutil.copytree(SQL, scripts)
    for path in (scripts / "migrations").glob("*.sql"):
        if path.name > "006_create_tax_year_file_documents.sql":
            path.unlink()
    return scripts


async def create_legacy_schema(connection, historical_sql):
    # L'ancienne procédure d'intégration chargeait le catalogue après le dernier SQL.
    for path in sorted((historical_sql / "migrations").glob("*.sql")):
        await connection.execute(path.read_text())
    await connection.execute((historical_sql / "seeds/001_system_categories.sql").read_text())


@pytest.mark.asyncio
async def test_adopt_restored_legacy_database(
    new_database, isolated_database, postgres_cli, historical_sql
):
    async with new_database() as reference, new_database() as restored:
        async with connect(reference) as connection:
            await migrate(connection, historical_sql)
        async with connect(isolated_database) as connection:
            await create_legacy_schema(connection, historical_sql)
            await connection.execute("""
                INSERT INTO users (email) VALUES ('migration@example.org');
                INSERT INTO accounts (
                    user_id, provider, account_type, name, currency, balance_current
                )
                SELECT id, 'manual', 'checking', 'Compte test', 'USD', 123.45 FROM users;
                INSERT INTO transactions (
                    user_id, account_id, external_id_hash, booking_date,
                    label_raw, amount, currency, raw_data_json
                )
                SELECT user_id, id, 'synthetic-import', DATE '2026-07-01',
                       'Import fictif', -18.43, 'USD', '{"source":"fixture"}'::jsonb
                FROM accounts;
                UPDATE users
                SET ignored_document_category_ids = ARRAY(
                    SELECT id FROM categories WHERE name = 'Assurances'
                );
            """)
            original_rows = await connection.fetch(FINANCIAL_ROWS)
            assert len(original_rows) == 1
            old_category = await connection.fetchrow(ASSURANCES)
            assert old_category["requires_document"] is False
        before = postgres_cli(
            "pg_dump", "--format=custom", "--dbname", isolated_database.database
        ).stdout
        postgres_cli(
            "pg_restore",
            "--single-transaction",
            "--dbname",
            restored.database,
            input_data=before,
        )

        async with connect(restored) as connection:
            with pytest.raises(ValueError, match="sans historique"):
                await migrate(connection, SQL)
            postgres_cli(
                "sh",
                "-s",
                "--",
                restored.database,
                reference.database,
                input_data=ADOPT,
            )
            assert (
                await connection.fetchval("SELECT count(*) FROM lifepilot_migrations")
                == 8
            )
            await migrate(connection, SQL)
            assert (
                await connection.fetchval("SELECT count(*) FROM lifepilot_migrations")
                == 12
            )
            assert await connection.fetch(FINANCIAL_ROWS) == original_rows
            assert await connection.fetchrow(ASSURANCES) == old_category

            repeat = postgres_cli(
                "sh",
                "-s",
                "--",
                restored.database,
                reference.database,
                input_data=ADOPT,
                check=False,
            )
            assert repeat.returncode != 0
            assert "possède déjà un journal" in repeat.stderr.decode()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("statement", "error"),
    [
        ("DROP INDEX idx_transactions_booking_date", "Schéma historique divergent"),
        (
            "DELETE FROM categories WHERE name = 'Assurances'",
            "Catalogue système divergent",
        ),
    ],
)
async def test_refuse_divergent_legacy_database(
    statement,
    error,
    new_database,
    isolated_database,
    postgres_cli,
    historical_sql,
):
    async with new_database() as reference:
        async with connect(reference) as connection:
            await migrate(connection, historical_sql)
        async with connect(isolated_database) as connection:
            await create_legacy_schema(connection, historical_sql)
            await connection.execute(statement)
            await connection.execute(
                "INSERT INTO users (email) VALUES ('migration@example.org')"
            )
            result = postgres_cli(
                "sh",
                "-s",
                "--",
                isolated_database.database,
                reference.database,
                input_data=ADOPT,
                check=False,
            )
            assert result.returncode != 0
            assert error in result.stderr.decode()
            assert (
                await connection.fetchval("SELECT to_regclass('lifepilot_migrations')")
                is None
            )
            assert (
                await connection.fetchval(
                    "SELECT count(*) FROM users WHERE email = 'migration@example.org'"
                )
                == 1
            )


@pytest.mark.asyncio
async def test_refuse_changed_reference(
    isolated_database, new_database, postgres_cli, historical_sql
):
    async with new_database() as reference:
        async with connect(reference) as connection:
            await migrate(connection, historical_sql)
            await connection.execute(
                "UPDATE lifepilot_migrations"
                " SET sha256 = repeat('0', 64) WHERE sequence = 8"
            )
        async with connect(isolated_database) as connection:
            await create_legacy_schema(connection, historical_sql)
            result = postgres_cli(
                "sh",
                "-s",
                "--",
                isolated_database.database,
                reference.database,
                input_data=ADOPT,
                check=False,
            )
            assert result.returncode != 0
            assert "Journal de référence incompatible" in result.stderr.decode()
            assert (
                await connection.fetchval("SELECT to_regclass('lifepilot_migrations')")
                is None
            )
