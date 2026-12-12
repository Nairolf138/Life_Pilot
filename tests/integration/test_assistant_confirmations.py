import asyncio
from datetime import datetime, timedelta
from hashlib import sha256

import pytest
import pytest_asyncio
from app.core.security import create_access_token
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

PREVIEW_URL = "/assistant/action-preview"
CONFIRM_URL = "/assistant/action-confirm"
ACTION = {
    "action_type": "create_reminder",
    "parameters": {
        "title": "Rappel fictif",
        "due_date": "2027-01-15",
        "reminder_date": "2027-01-10",
        "severity": "warning",
    },
    "reason": "Test de confirmation",
}

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def users(client, db_session):
    result = await db_session.execute(
        text(
            "INSERT INTO users (email) VALUES ('alice@example.org'), ('bob@example.org')"
            " RETURNING id, email"
        )
    )
    await db_session.commit()
    return {row.email.split("@")[0]: row.id for row in result}


def auth_headers(user_id):
    token = create_access_token(str(user_id), additional_claims={"typ": "access"})
    return {"Authorization": f"Bearer {token}"}


async def preview(client, headers):
    response = await client.post(PREVIEW_URL, headers=headers, json={"action": ACTION})
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()


async def test_confirmation_is_bound_to_the_authenticated_user_and_action(
    client, db_session, users
):
    owner = auth_headers(users["alice"])
    other_user = auth_headers(users["bob"])
    before = await db_session.scalar(text("SELECT statement_timestamp()"))
    first = await preview(client, owner)
    second = await preview(client, owner)
    after = await db_session.scalar(text("SELECT statement_timestamp()"))
    token = first["preview_token"]
    assert token != second["preview_token"]
    assert (
        before + timedelta(minutes=5)
        <= datetime.fromisoformat(first["expires_at"])
        <= after + timedelta(minutes=5)
    )
    assert "15/01/2027" in first["summary"]
    stored_hashes = await db_session.scalars(
        text("SELECT token_hash FROM assistant_action_previews")
    )
    assert set(stored_hashes) == {
        sha256(issued["preview_token"].encode()).digest() for issued in (first, second)
    }

    confirmation = {"action": ACTION, "preview_token": token, "confirm": True}
    assert (await client.post(PREVIEW_URL, json={"action": ACTION})).status_code == 401
    assert (await client.post(CONFIRM_URL, json=confirmation)).status_code == 401
    cases = (
        (other_user, confirmation, 409),
        (owner, {**confirmation, "confirm": False}, 400),
        (owner, {**confirmation, "preview_token": "0" * 64}, 409),
        (owner, {**confirmation, "action": {**ACTION, "reason": "Autre motif"}}, 409),
        (
            owner,
            {
                **confirmation,
                "action": {
                    **ACTION,
                    "parameters": {**ACTION["parameters"], "due_date": "2027-01-16"},
                },
            },
            409,
        ),
    )
    for headers, body, expected_status in cases:
        response = await client.post(CONFIRM_URL, headers=headers, json=body)
        assert response.status_code == expected_status, response.text
    assert await db_session.scalar(text("SELECT count(*) FROM reminders")) == 0

    response = await client.post(CONFIRM_URL, headers=owner, json=confirmation)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "executed"
    assert response.json()["result"]["due_date"] == "2027-01-15"
    assert response.json()["result"]["severity"] == "warning"
    replay = await client.post(CONFIRM_URL, headers=owner, json=confirmation)
    assert replay.status_code == 409
    rows = (
        await db_session.execute(text("SELECT user_id, title FROM reminders"))
    ).all()
    assert rows == [(users["alice"], "Rappel fictif")]
    listed = await client.get("/reminders", headers=owner)
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["reminder_date"] == "2027-01-10"


async def test_expired_preview_is_rejected_and_purged(client, db_session, users):
    headers = auth_headers(users["alice"])
    issued = await preview(client, headers)
    await db_session.execute(
        text(
            "UPDATE assistant_action_previews SET expires_at = statement_timestamp() - interval '1 second'"
        )
    )
    await db_session.commit()
    response = await client.post(
        CONFIRM_URL,
        headers=headers,
        json={
            "action": ACTION,
            "preview_token": issued["preview_token"],
            "confirm": True,
        },
    )
    assert response.status_code == 409
    assert await db_session.scalar(text("SELECT count(*) FROM reminders")) == 0

    invalid = {**ACTION, "parameters": {"due_date": "date fictive invalide"}}
    invalid_preview = await client.post(
        PREVIEW_URL, headers=headers, json={"action": invalid}
    )
    assert invalid_preview.status_code == 422
    await preview(client, headers)
    stored = (
        await db_session.scalars(
            text("SELECT token_hash FROM assistant_action_previews")
        )
    ).all()
    assert len(stored) == 1
    assert stored[0] != sha256(issued["preview_token"].encode()).digest()


async def test_concurrent_confirmations_create_only_one_reminder(
    client, db_session, users
):
    headers = auth_headers(users["alice"])
    issued = await preview(client, headers)
    confirmation = {
        "action": ACTION,
        "preview_token": issued["preview_token"],
        "confirm": True,
    }
    responses = await asyncio.gather(
        client.post(CONFIRM_URL, headers=headers, json=confirmation),
        client.post(CONFIRM_URL, headers=headers, json=confirmation),
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert await db_session.scalar(text("SELECT count(*) FROM reminders")) == 1
    assert (
        await db_session.scalar(text("SELECT count(*) FROM assistant_action_previews"))
        == 0
    )


async def test_failed_reminder_write_does_not_consume_preview(
    client, db_session, users
):
    headers = auth_headers(users["alice"])
    issued = await preview(client, headers)
    confirmation = {
        "action": ACTION,
        "preview_token": issued["preview_token"],
        "confirm": True,
    }
    await db_session.execute(
        text("ALTER TABLE reminders ADD CONSTRAINT fixture_write_failure CHECK (false)")
    )
    await db_session.commit()
    with pytest.raises(IntegrityError, match="fixture_write_failure"):
        await client.post(CONFIRM_URL, headers=headers, json=confirmation)
    assert await db_session.scalar(text("SELECT count(*) FROM reminders")) == 0
    assert (
        await db_session.scalar(text("SELECT count(*) FROM assistant_action_previews"))
        == 1
    )
    await db_session.execute(
        text("ALTER TABLE reminders DROP CONSTRAINT fixture_write_failure")
    )
    await db_session.commit()
    retried = await client.post(CONFIRM_URL, headers=headers, json=confirmation)
    assert retried.status_code == 200, retried.text
