from pathlib import Path

import asyncpg
import pytest

PERMISSIONS = (
    Path(__file__).resolve().parents[2] / "database/permissions/api_runtime.sql"
)


@pytest.mark.asyncio
async def test_api_role_can_append_audit_events_with_server_metadata(db_engine):
    url = db_engine.url.set(drivername="postgresql")
    connection = await asyncpg.connect(url.render_as_string(hide_password=False))
    try:
        await connection.execute(PERMISSIONS.read_text())
        await connection.execute("SET ROLE lifepilot_api")
        await connection.execute("""
            INSERT INTO audit_logs (actor, action, entity_type, result)
            VALUES ('system', 'login', 'user', 'failure')
        """)
        for statement in (
            "SELECT * FROM audit_logs",
            "UPDATE audit_logs SET result = 'success' WHERE false",
            "DELETE FROM audit_logs WHERE false",
            "SELECT * FROM lifepilot_migrations",
            "DELETE FROM users WHERE false",
            "INSERT INTO audit_logs (actor, action, entity_type, created_at)"
            " VALUES ('system', 'creation', 'user', now())",
        ):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await connection.execute(statement)
        assert not await connection.fetchval(
            "SELECT has_table_privilege('audit_logs', 'TRUNCATE')"
        )
        assert not await connection.fetchval(
            "SELECT has_schema_privilege('public', 'CREATE')"
        )

        await connection.execute("RESET ROLE")
        events = await connection.fetch("SELECT id, result, created_at FROM audit_logs")
        assert len(events) == 1
        assert events[0]["result"] == "failure"
        assert events[0]["id"] is not None and events[0]["created_at"] is not None
    finally:
        await connection.close()
