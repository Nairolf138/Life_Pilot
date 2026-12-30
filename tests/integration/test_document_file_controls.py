from pathlib import Path
from uuid import UUID

import httpx
import pytest
import pytest_asyncio
from app.core.config import get_settings
from app.core.logging import CORRELATION_ID_HEADER
from app.core.security import create_access_token
from app.services.storage_service import (
    MAX_DOCUMENT_FILE_BYTES,
    MAX_DOCUMENT_REQUEST_BYTES,
)
from sqlalchemy import text

UPLOAD = "/documents/upload"
N8N_UPLOAD = "/internal/n8n/documents"
N8N_SECRET = "fixture-documents-n8n-secret"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def accounts(db_session):
    result = await db_session.execute(
        text(
            "INSERT INTO users (email) VALUES ('owner@example.org'), ('other@example.org')"
            " RETURNING id, email"
        )
    )
    await db_session.commit()
    return {row.email.split("@")[0]: row.id for row in result}


def bearer(user_id):
    token = create_access_token(str(user_id), additional_claims={"typ": "access"})
    return {"Authorization": f"Bearer {token}"}


async def document_audit_events(db_session):
    events = await db_session.execute(
        text(
            """
            SELECT action, user_id, result, correlation_id, entity_id, entity_type, actor,
                   created_at,
                   (before_json IS NULL AND after_json IS NULL AND reason IS NULL) AS payload_empty
            FROM audit_logs
            """
        )
    )
    rows = events.all()
    assert all(row.created_at is not None and row.payload_empty for row in rows)
    return rows


@pytest.mark.parametrize("route", [UPLOAD, N8N_UPLOAD])
async def test_multipart_limit_also_applies_to_streams_without_content_length(
    client, route
):
    async def oversized_body():
        yield b'--fixture\r\nContent-Disposition: form-data; name="file"; filename="fixture.txt"\r\n\r\n'
        chunk = b"x" * (256 * 1024)
        for _ in range(MAX_DOCUMENT_REQUEST_BYTES // len(chunk) + 1):
            yield chunk
        yield b"\r\n--fixture--\r\n"

    request = client.build_request(
        "POST",
        route,
        headers={"Content-Type": "multipart/form-data; boundary=fixture"},
        content=oversized_body(),
    )
    assert "Content-Length" not in request.headers
    response = await client.send(request)
    assert response.status_code == 413, response.text


async def test_manual_upload_rejects_empty_oversized_and_additional_files(
    client, db_session, accounts, tmp_path
):
    headers = bearer(accounts["owner"])
    metadata = {"document_type": "invoice"}
    cases = (
        ([("file", ("empty.txt", b"", "text/plain"))], 422),
        (
            [
                (
                    "file",
                    ("large.txt", b"x" * (MAX_DOCUMENT_FILE_BYTES + 1), "text/plain"),
                )
            ],
            413,
        ),
        (
            [
                ("file", ("first.txt", b"Fictive facture", "text/plain")),
                ("other", ("second.txt", b"Fictive annexe", "text/plain")),
            ],
            400,
        ),
    )
    for files, expected in cases:
        response = await client.post(
            UPLOAD, headers=headers, data=metadata, files=files
        )
        assert response.status_code == expected, response.text
    assert await db_session.scalar(text("SELECT count(*) FROM documents")) == 0
    assert not list((tmp_path / "documents").rglob("*"))


async def test_private_download_checks_owner_and_file_integrity(
    client, db_session, accounts, tmp_path
):
    headers = bearer(accounts["owner"])
    content = b"Facture synthetique de test"
    params = {
        "headers": headers,
        "data": {"document_type": "invoice"},
        "files": {"file": ("fixture.txt", content, "text/plain")},
    }
    upload = await client.post(UPLOAD, **params)
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["document"]["id"]
    duplicate = await client.post(UPLOAD, **params)
    assert duplicate.status_code == 201
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["document"]["id"] == document_id

    url = f"/documents/{document_id}/download"
    assert (await client.get(url)).status_code == 401
    unauthorized = await client.get(url, headers=bearer(accounts["other"]))
    assert unauthorized.status_code == 404
    download = await client.get(url, headers=headers)
    assert download.status_code == 200 and download.content == content
    assert download.headers["Content-Type"].startswith("text/plain")
    assert download.headers["Content-Disposition"].startswith("attachment;")
    assert download.headers["Cache-Control"] == "no-store"
    assert download.headers["X-Content-Type-Options"] == "nosniff"

    path = await db_session.scalar(
        text("SELECT file_path FROM documents WHERE id = :id"),
        {"id": UUID(document_id)},
    )
    (tmp_path / "documents" / path).write_bytes(b"Contenu de test modifie")
    altered = await client.get(url, headers=headers)
    assert altered.status_code == 409

    rows = await document_audit_events(db_session)
    expected = {
        UUID(unauthorized.headers[CORRELATION_ID_HEADER]): (
            accounts["other"],
            "failure",
        ),
        UUID(download.headers[CORRELATION_ID_HEADER]): (accounts["owner"], "success"),
        UUID(altered.headers[CORRELATION_ID_HEADER]): (accounts["owner"], "failure"),
    }
    assert len(rows) == len(expected)
    for row in rows:
        assert row.action == "document_download"
        assert (row.user_id, row.result) == expected[row.correlation_id]
        assert row.entity_id == UUID(document_id)
        assert row.entity_type == "document" and row.actor == "user"


async def test_metadata_audits_list_and_detail_without_exposing_other_accounts(
    client, db_session, accounts
):
    owner = bearer(accounts["owner"])
    other = bearer(accounts["other"])
    uploaded = await client.post(
        UPLOAD,
        headers=owner,
        data={"document_type": "invoice"},
        files={"file": ("fixture.txt", b"Document prive fictif", "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = UUID(uploaded.json()["document"]["id"])
    url = f"/documents/{document_id}"

    listing = await client.get("/documents", headers=owner)
    assert listing.status_code == 200
    assert [document["id"] for document in listing.json()] == [str(document_id)]
    other_listing = await client.get("/documents", headers=other)
    assert other_listing.status_code == 200 and other_listing.json() == []
    detail = await client.get(url, headers=owner)
    assert detail.status_code == 200 and detail.json()["id"] == str(document_id)
    refused = await client.get(url, headers=other)
    assert refused.status_code == 404

    expected = {
        UUID(listing.headers[CORRELATION_ID_HEADER]): (
            accounts["owner"],
            "document_collection",
            None,
            "success",
        ),
        UUID(other_listing.headers[CORRELATION_ID_HEADER]): (
            accounts["other"],
            "document_collection",
            None,
            "success",
        ),
        UUID(detail.headers[CORRELATION_ID_HEADER]): (
            accounts["owner"],
            "document",
            document_id,
            "success",
        ),
        UUID(refused.headers[CORRELATION_ID_HEADER]): (
            accounts["other"],
            "document",
            document_id,
            "failure",
        ),
    }
    events = await document_audit_events(db_session)
    assert len(events) == len(expected)
    for event in events:
        assert event.action == "document_read" and event.actor == "user"
        assert (
            event.user_id,
            event.entity_type,
            event.entity_id,
            event.result,
        ) == expected[event.correlation_id]


@pytest.mark.parametrize(
    ("suffix", "action"), [("/download", "document_download"), ("", "document_read")]
)
async def test_private_read_requires_a_successful_audit_write(
    client, db_session, accounts, suffix, action
):
    headers = bearer(accounts["owner"])
    content = b"Contenu prive synthetique"
    upload = await client.post(
        UPLOAD,
        headers=headers,
        data={"document_type": "invoice"},
        files={"file": ("fixture.txt", content, "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["document"]["id"]
    url = f"/documents/{document_id}{suffix}"
    await db_session.execute(
        text(
            "ALTER TABLE audit_logs ADD CONSTRAINT fixture_read_audit_failure"
            " CHECK (action NOT IN ('document_download', 'document_read'))"
        )
    )
    await db_session.commit()

    from app.main import create_app

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False),
        base_url="http://testserver",
    ) as error_client:
        failed = await error_client.get(url, headers=headers)
    assert failed.status_code == 500
    assert content not in failed.content
    assert document_id.encode() not in failed.content
    assert await db_session.scalar(text("SELECT count(*) FROM audit_logs")) == 0

    await db_session.execute(
        text("ALTER TABLE audit_logs DROP CONSTRAINT fixture_read_audit_failure")
    )
    await db_session.commit()
    retried = await client.get(url, headers=headers)
    assert retried.status_code == 200
    if suffix:
        assert retried.content == content
    else:
        assert retried.json()["id"] == document_id
    (event,) = await document_audit_events(db_session)
    assert event.action == action and event.result == "success"


async def test_internal_upload_checks_pdf_content(
    client, db_session, accounts, monkeypatch, tmp_path
):
    monkeypatch.setattr(get_settings(), "n8n_internal_secret", N8N_SECRET)
    params = {"data": {"user_id": str(accounts["owner"])}}
    declared_pdf = {"file": ("fixture.pdf", b"Facture test", "application/pdf")}
    unauthenticated = await client.post(N8N_UPLOAD, files=declared_pdf, **params)
    assert unauthenticated.status_code == 401

    headers = {"X-N8N-Secret": N8N_SECRET}
    rejected = await client.post(
        N8N_UPLOAD, headers=headers, files=declared_pdf, **params
    )
    assert rejected.status_code == 415, rejected.text
    assert await db_session.scalar(text("SELECT count(*) FROM documents")) == 0
    assert not list((tmp_path / "documents").rglob("*"))

    pdf = (FIXTURES / "fulli_invoice_sample.pdf").read_bytes()
    accepted = await client.post(
        N8N_UPLOAD,
        headers=headers,
        files={"file": ("fixture.pdf", pdf, "application/octet-stream")},
        **params,
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["document"]["mime_type"] == "application/pdf"
    assert accepted.json()["extraction"]["extraction_status"] == "text_extracted"

    document_id = UUID(accepted.json()["document"]["id"])
    extract_url = f"/documents/{document_id}/extract"
    refused = await client.post(extract_url, headers=bearer(accounts["other"]))
    assert refused.status_code == 404
    extracted = await client.post(extract_url, headers=bearer(accounts["owner"]))
    assert (
        extracted.status_code == 200
        and extracted.json()["extraction_status"] == "text_extracted"
    )
    expected = {
        UUID(accepted.headers[CORRELATION_ID_HEADER]): (
            accounts["owner"],
            "n8n",
            "success",
        ),
        UUID(refused.headers[CORRELATION_ID_HEADER]): (
            accounts["other"],
            "user",
            "failure",
        ),
        UUID(extracted.headers[CORRELATION_ID_HEADER]): (
            accounts["owner"],
            "user",
            "success",
        ),
    }
    events = await document_audit_events(db_session)
    assert len(events) == len(expected)
    for event in events:
        assert (
            event.action == "document_extraction_read"
            and event.entity_id == document_id
        )
        assert (event.user_id, event.actor, event.result) == expected[
            event.correlation_id
        ]
