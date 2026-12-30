"""Service centralisé d'écriture des journaux d'audit Life Pilot."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession


class AuditActor(StrEnum):
    """Acteurs autorisés à produire une entrée d'audit."""

    USER = "user"
    SYSTEM = "system"
    WORKER = "worker"
    N8N = "n8n"


class AuditAction(StrEnum):
    """Actions métier journalisées dans la table audit_logs."""

    CREATION = "creation"
    MODIFICATION = "modification"
    LOGICAL_DELETION = "logical_deletion"
    IMPORT = "import"
    CATEGORIZATION = "categorization"
    MATCHING = "matching"
    LOGIN = "login"
    DOCUMENT_DOWNLOAD = "document_download"
    DOCUMENT_READ = "document_read"
    DOCUMENT_EXTRACTION_READ = "document_extraction_read"


class AuditResult(StrEnum):
    """Résultat d'une action auditée."""

    SUCCESS = "success"
    FAILURE = "failure"


@dataclass(frozen=True, slots=True)
class AuditLogEntry:
    """Données nécessaires à la création d'une entrée d'audit."""

    actor: AuditActor
    action: AuditAction
    entity_type: str
    user_id: UUID | None = None
    entity_id: UUID | None = None
    before_state: Mapping[str, Any] | None = None
    after_state: Mapping[str, Any] | None = None
    reason: str | None = None
    result: AuditResult | None = None
    correlation_id: UUID | None = None


class AuditLogService:
    """Service dédié à l'enregistrement des changements auditables."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, entry: AuditLogEntry) -> None:
        """Ajoute une entrée d'audit dans la transaction courante."""

        await self._session.execute(
            text(
                """
                INSERT INTO audit_logs (
                    user_id, actor, action, entity_type, entity_id,
                    before_json, after_json, reason, result, correlation_id
                ) VALUES (
                    :user_id, :actor, :action, :entity_type, :entity_id,
                    :before_json, :after_json, :reason, :result, :correlation_id
                )
                """
            ).bindparams(
                bindparam("before_json", type_=JSONB(none_as_null=True)),
                bindparam("after_json", type_=JSONB(none_as_null=True)),
            ),
            {
                "user_id": entry.user_id,
                "actor": entry.actor.value,
                "action": entry.action.value,
                "entity_type": entry.entity_type,
                "entity_id": entry.entity_id,
                "before_json": dict(entry.before_state) if entry.before_state else None,
                "after_json": dict(entry.after_state) if entry.after_state else None,
                "reason": entry.reason,
                "result": entry.result,
                "correlation_id": entry.correlation_id,
            },
        )
