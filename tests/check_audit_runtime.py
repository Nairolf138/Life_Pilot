"""Vérifie la connexion du conteneur API en mode PostgreSQL restreint."""

import asyncio
import os

from sqlalchemy import text

from app.db.session import AsyncSessionLocal
from app.services.audit_log_service import (
    AuditAction,
    AuditActor,
    AuditLogEntry,
    AuditLogService,
    AuditResult,
)


async def check_runtime_audit_rights() -> None:
    assert not os.getenv("POSTGRES_PASSWORD")
    async with AsyncSessionLocal() as session:
        privileges = await session.execute(
            text(
                """
                SELECT session_user, current_user,
                       has_table_privilege('public.audit_logs', 'SELECT'),
                       has_table_privilege('public.audit_logs', 'UPDATE'),
                       has_table_privilege('public.audit_logs', 'DELETE')
                """
            )
        )
        assert privileges.one() == (
            "lifepilot_api",
            "lifepilot_api",
            False,
            False,
            False,
        )
        await AuditLogService(session).record(
            AuditLogEntry(
                actor=AuditActor.SYSTEM,
                action=AuditAction.LOGIN,
                entity_type="user",
                result=AuditResult.FAILURE,
            )
        )
        await session.commit()


if __name__ == "__main__":
    asyncio.run(check_runtime_audit_rights())
