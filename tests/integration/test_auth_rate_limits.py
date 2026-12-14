import asyncio

import httpx
import pytest
from app.core.security import create_access_token
from sqlalchemy import text

LOGIN = {
    "email": "rate-limit-fixture@example.org",
    "password": "FictitiousTestPassword!",
}
pytestmark = pytest.mark.asyncio


async def test_login_limit_is_shared_and_expires(client, db_session):
    responses = await asyncio.gather(
        *(client.post("/auth/login", json=LOGIN) for _ in range(13))
    )
    assert (
        sorted(response.status_code for response in responses) == [401] * 10 + [429] * 3
    )
    for denied in (response for response in responses if response.status_code == 429):
        assert 1 <= int(denied.headers["Retry-After"]) <= 60
    assert await db_session.scalar(text("SELECT count(*) FROM audit_logs")) == 10

    from app.main import create_app

    # Un autre objet FastAPI consulte les mêmes compteurs, sur une autre session SQL.
    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 12345)),
        base_url="http://testserver",
    ) as same_address:
        assert (await same_address.post("/auth/login", json=LOGIN)).status_code == 429
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.10", 12345)),
        base_url="http://testserver",
    ) as other_address:
        assert (await other_address.post("/auth/login", json=LOGIN)).status_code == 401

    await db_session.execute(
        text(
            "UPDATE auth_rate_limits SET expires_at = statement_timestamp() - interval '1 second'"
            " WHERE route = 'login' AND attempts = 10"
        )
    )
    await db_session.commit()
    assert (await client.post("/auth/login", json=LOGIN)).status_code == 401
    rows = (
        await db_session.scalars(text("SELECT attempts FROM auth_rate_limits"))
    ).all()
    assert rows == [1, 1]


async def test_refresh_has_its_own_limit_and_keeps_valid_tokens_usable(
    client, db_session
):
    user_id = await db_session.scalar(
        text(
            "INSERT INTO users (email) VALUES ('refresh-fixture@example.org') RETURNING id"
        )
    )
    await db_session.commit()
    refresh_token = create_access_token(
        str(user_id), additional_claims={"typ": "refresh"}
    )
    valid_request = {"refresh_token": refresh_token}
    success = await client.post("/auth/refresh", json=valid_request)
    assert success.status_code == 200
    assert "access_token" in success.json()

    for _ in range(59):
        invalid = await client.post(
            "/auth/refresh", json={"refresh_token": "fixture" * 5}
        )
        assert invalid.status_code == 401
    limited = await client.post("/auth/refresh", json=valid_request)
    assert limited.status_code == 429
    assert 1 <= int(limited.headers["Retry-After"]) <= 60
    assert (await client.post("/auth/login", json=LOGIN)).status_code == 401
