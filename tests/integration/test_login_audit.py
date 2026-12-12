from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from app.core.logging import CORRELATION_ID_HEADER
from app.core.security import get_password_hash
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

LOGIN = "/auth/login"
EMAIL = "audit-user@example.org"
PASSWORD = "MotDePasseFictif2026!"
pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def account(db_session):
    user_id = await db_session.scalar(
        text(
            "INSERT INTO users (email, password_hash) VALUES (:email, :hash) RETURNING id"
        ),
        {"email": EMAIL, "hash": get_password_hash(PASSWORD)},
    )
    await db_session.commit()
    return user_id


async def test_login_persists_audit_events_with_authentication_outcomes(
    client, db_session, account
):
    request_id = uuid4()
    success = await client.post(
        LOGIN,
        json={"email": EMAIL, "password": PASSWORD},
        headers={CORRELATION_ID_HEADER: str(request_id)},
    )
    assert success.status_code == 200, success.text
    assert success.headers[CORRELATION_ID_HEADER] == str(request_id)
    me = await client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {success.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["id"] == str(account)

    invalid_id = "untrusted-header@example.org"
    wrong_password = await client.post(
        LOGIN,
        json={"email": EMAIL, "password": "WrongSyntheticPassword!"},
        headers={CORRELATION_ID_HEADER: invalid_id},
    )
    unknown_account = await client.post(
        LOGIN, json={"email": "unknown@example.org", "password": PASSWORD}
    )
    assert wrong_password.status_code == unknown_account.status_code == 401
    assert wrong_password.json() == unknown_account.json()
    assert (
        wrong_password.headers["WWW-Authenticate"]
        == unknown_account.headers["WWW-Authenticate"]
        == "Bearer"
    )

    wrong_password_id = UUID(wrong_password.headers[CORRELATION_ID_HEADER])
    unknown_account_id = UUID(unknown_account.headers[CORRELATION_ID_HEADER])
    assert len({request_id, wrong_password_id, unknown_account_id}) == 3
    result = await db_session.execute(
        text(
            """
            SELECT correlation_id, actor, user_id, entity_type, entity_id, result,
                   (before_json IS NULL AND after_json IS NULL AND reason IS NULL) AS payload_empty,
                   created_at
            FROM audit_logs WHERE action = 'login'
            """
        )
    )
    rows = result.all()
    assert len(rows) == 3
    assert {
        row.correlation_id: (row.actor, row.user_id, row.entity_id, row.result)
        for row in rows
    } == {
        request_id: ("user", account, account, "success"),
        wrong_password_id: ("system", None, account, "failure"),
        unknown_account_id: ("system", None, None, "failure"),
    }
    for row in rows:
        assert row.entity_type == "user"
        assert row.created_at is not None
        assert row.payload_empty


async def test_login_needs_a_committed_audit_event_to_issue_tokens(
    client, db_session, account
):
    await db_session.execute(
        text(
            "ALTER TABLE audit_logs ADD CONSTRAINT fixture_audit_failure CHECK (action <> 'login')"
        )
    )
    await db_session.commit()

    with pytest.raises(IntegrityError, match="fixture_audit_failure"):
        await client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
    assert await db_session.scalar(text("SELECT count(*) FROM audit_logs")) == 0

    await db_session.execute(
        text("ALTER TABLE audit_logs DROP CONSTRAINT fixture_audit_failure")
    )
    await db_session.commit()
    retried = await client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
    assert retried.status_code == 200
    event = (
        await db_session.execute(text("SELECT user_id, result FROM audit_logs"))
    ).one()
    assert event == (account, "success")
