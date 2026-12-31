"""Écrit ou contrôle le jeu de données du test de restauration locale."""

import asyncio
import sys
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.services.document_service import DocumentService
from app.services.storage_service import StorageService

OWNER = UUID(int=1)
ACCOUNT = UUID(int=2)
TRANSACTION = UUID(int=3)
DOCUMENT = UUID(int=4)
CONTENT = b"Facture synthetique de test de restauration LifePilot\n"


async def check_backup_data(mode: str) -> None:
    settings = get_settings()
    assert settings.storage_backend == "local"
    storage = StorageService(settings)
    values = {"owner": OWNER, "account": ACCOUNT, "txn": TRANSACTION, "doc": DOCUMENT}
    async with AsyncSessionLocal() as session:
        if mode == "seed":
            stored = storage.upload_document_bytes(
                user_id=OWNER,
                document_type="invoice",
                filename="fixture.txt",
                mime_type="text/plain",
                content=CONTENT,
            )
            for statement in (
                "INSERT INTO users (id, email) VALUES (:owner, 'backup@example.org')",
                """INSERT INTO accounts (id, user_id, provider, account_type, name, currency, balance_current)
                   VALUES (:account, :owner, 'manual', 'checking', 'Compte fictif', 'USD', 123.45)""",
                """INSERT INTO transactions (id, user_id, account_id, booking_date, label_raw, amount, currency, raw_data_json)
                   VALUES (:txn, :owner, :account, DATE '2026-07-01', 'Fixture', -18.43, 'USD', '{"source":"csv-fixture"}')""",
                """INSERT INTO documents (id, user_id, document_type, title, currency, amount, linked_transaction_id,
                                          mime_type, file_path, file_hash)
                   VALUES (:doc, :owner, 'invoice', 'Facture fictive', 'USD', 18.43, :txn, 'text/plain', :path, :hash)""",
                "UPDATE transactions SET linked_document_id = :doc WHERE id = :txn",
            ):
                await session.execute(
                    text(statement),
                    {**values, "path": stored.file_path, "hash": stored.file_hash},
                )
            await session.commit()
            return

        assert mode == "verify"
        result = await session.execute(
            text("""
                SELECT a.balance_current, a.currency, t.amount, t.currency, t.booking_date,
                       t.raw_data_json ->> 'source', t.linked_document_id, d.linked_transaction_id,
                       d.amount, d.currency
                FROM accounts AS a JOIN transactions AS t ON a.id = t.account_id
                JOIN documents AS d ON d.id = t.linked_document_id
                WHERE a.id = :account AND a.user_id = :owner AND d.user_id = :owner
            """),
            values,
        )
        assert result.one() == (
            Decimal("123.45"),
            "USD",
            Decimal("-18.43"),
            "USD",
            date(2026, 7, 1),
            "csv-fixture",
            DOCUMENT,
            TRANSACTION,
            Decimal("18.43"),
            "USD",
        )
        downloaded = await DocumentService(session, storage).download_document(
            OWNER, DOCUMENT
        )
        assert downloaded.content == CONTENT
        print("Montants, provenance, rapprochement et fichier vérifiés")


if __name__ == "__main__":
    asyncio.run(check_backup_data(sys.argv[1]))
