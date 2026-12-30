import asyncio
import shutil
from pathlib import Path

import asyncpg
import pytest
from app.db.migrate import migrate

SQL = Path(__file__).resolve().parents[2] / "database"
PREVIEW_MIGRATION = "007_assistant_action_previews.sql"
AUDIT_MIGRATION = "008_audit_login.sql"
RATE_LIMIT_MIGRATION = "009_auth_rate_limits.sql"
DOWNLOAD_AUDIT_MIGRATION = "010_audit_document_download.sql"
READ_AUDIT_MIGRATION = "011_audit_document_reads.sql"


@pytest.mark.asyncio
async def test_migrations_replay_and_upgrade(isolated_database, tmp_path):
    scripts = tmp_path / "database"
    shutil.copytree(SQL, scripts)
    preview_script = scripts / "migrations" / PREVIEW_MIGRATION
    preview_script.unlink()
    audit_script = scripts / "migrations" / AUDIT_MIGRATION
    audit_script.unlink()
    rate_limit_script = scripts / "migrations" / RATE_LIMIT_MIGRATION
    rate_limit_script.unlink()
    download_audit_script = scripts / "migrations" / DOWNLOAD_AUDIT_MIGRATION
    download_audit_script.unlink()
    read_audit_script = scripts / "migrations" / READ_AUDIT_MIGRATION
    read_audit_script.unlink()
    url = isolated_database.render_as_string(hide_password=False)
    first = await asyncpg.connect(url)
    second = await asyncpg.connect(url)
    try:
        await asyncio.gather(migrate(first, scripts), migrate(second, scripts))
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 8
        assert (
            await first.fetchval(
                "SELECT requires_document FROM categories WHERE name = 'Assurances'"
            )
            is True
        )
        await first.execute(
            "INSERT INTO users (email, password_hash) VALUES ('test@example.org', 'fixture')"
        )
        reminder_id = await first.fetchval(
            "INSERT INTO reminders (user_id, title, due_date)"
            " SELECT id, 'Rappel historique', DATE '2027-01-15' FROM users RETURNING id"
        )
        shutil.copyfile(SQL / "migrations" / PREVIEW_MIGRATION, preview_script)
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 9
        assert (
            await first.fetchval("SELECT count(*) FROM assistant_action_previews") == 0
        )
        assert await first.fetchval("SELECT email FROM users") == "test@example.org"
        assert await first.fetchval("SELECT id FROM reminders") == reminder_id

        legacy_event = await first.fetchrow(
            "INSERT INTO audit_logs (user_id, actor, action, entity_type, after_json)"
            " SELECT id, 'user', 'modification', 'reminder', '{\"status\":\"pending\"}' FROM users"
            " RETURNING *"
        )
        shutil.copyfile(SQL / "migrations" / AUDIT_MIGRATION, audit_script)
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 10
        event = await first.fetchrow(
            "SELECT * FROM audit_logs WHERE id = $1", legacy_event["id"]
        )
        assert dict(event) == {
            **dict(legacy_event),
            "result": None,
            "correlation_id": None,
        }
        with pytest.raises(
            asyncpg.CheckViolationError, match="audit_logs_login_result_check"
        ):
            await first.execute(
                "INSERT INTO audit_logs (actor, action, entity_type) VALUES ('system', 'login', 'user')"
            )

        shutil.copyfile(SQL / "migrations" / RATE_LIMIT_MIGRATION, rate_limit_script)
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 11
        assert await first.fetchval("SELECT count(*) FROM auth_rate_limits") == 0
        assert (
            await first.fetchrow("SELECT * FROM audit_logs WHERE id = $1", event["id"])
            == event
        )

        shutil.copyfile(
            SQL / "migrations" / DOWNLOAD_AUDIT_MIGRATION, download_audit_script
        )
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 12
        assert (
            await first.fetchrow("SELECT * FROM audit_logs WHERE id = $1", event["id"])
            == event
        )
        with pytest.raises(
            asyncpg.CheckViolationError,
            match="audit_logs_document_download_result_check",
        ):
            await first.execute(
                "INSERT INTO audit_logs (actor, action, entity_type)"
                " VALUES ('user', 'document_download', 'document')"
            )

        shutil.copyfile(SQL / "migrations" / READ_AUDIT_MIGRATION, read_audit_script)
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM lifepilot_migrations") == 13
        assert (
            await first.fetchrow("SELECT * FROM audit_logs WHERE id = $1", event["id"])
            == event
        )
        with pytest.raises(
            asyncpg.CheckViolationError, match="audit_logs_document_read_result_check"
        ):
            await first.execute(
                "INSERT INTO audit_logs (actor, action, entity_type)"
                " VALUES ('user', 'document_read', 'document')"
            )

        new_script = scripts / "migrations/012_test.sql"
        new_script.write_text("CREATE TABLE migration_probe (id int); SELECT 1 / 0;")
        with pytest.raises(asyncpg.DivisionByZeroError):
            await migrate(first, scripts)
        assert await first.fetchval("SELECT to_regclass('migration_probe')") is None
        new_script.write_text("CREATE TABLE migration_probe (id int);")
        await migrate(first, scripts)
        assert await first.fetchval("SELECT count(*) FROM users") == 1
        new_script.write_text("DROP TABLE migration_probe;")
        with pytest.raises(ValueError, match="Historique incompatible"):
            await migrate(first, scripts)
        assert (
            await first.fetchval("SELECT to_regclass('migration_probe')")
            == "migration_probe"
        )
    finally:
        await first.close()
        await second.close()


@pytest.mark.asyncio
async def test_untracked_schema_is_preserved(isolated_database):
    conn = await asyncpg.connect(
        isolated_database.render_as_string(hide_password=False)
    )
    try:
        await conn.execute(
            "CREATE TABLE legacy (id int); INSERT INTO legacy VALUES (42)"
        )
        with pytest.raises(ValueError, match="sans historique"):
            await migrate(conn, SQL)
        assert await conn.fetchval("SELECT id FROM legacy") == 42
        assert await conn.fetchval("SELECT to_regclass('lifepilot_migrations')") is None
    finally:
        await conn.close()
