from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.security import ALGORITHM, create_access_token
from app.services.auth_service import TokenType, decode_token_subject

TEST_KEY = "fixture-test-key-for-jwt-signatures-only"


@pytest.fixture(autouse=True)
def configure_token_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", SecretStr(TEST_KEY))


@pytest.mark.parametrize("token_type", list(TokenType))
def test_token_round_trip(token_type):
    token = create_access_token("synthetic-user", additional_claims={"typ": token_type})
    assert decode_token_subject(token, token_type) == "synthetic-user"


@pytest.mark.parametrize("token_type", list(TokenType))
def test_key_rotation_invalidates_existing_tokens(monkeypatch, token_type):
    old_token = jwt.encode(
        {
            "sub": "synthetic-user",
            "typ": token_type,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        TEST_KEY,
        algorithm=ALGORITHM,
    )
    assert decode_token_subject(old_token, token_type) == "synthetic-user"
    new_key = SecretStr("fixture-rotated-key-for-jwt-signatures-only")
    monkeypatch.setattr(get_settings(), "secret_key", new_key)

    with pytest.raises(HTTPException) as error:
        decode_token_subject(old_token, token_type)
    assert error.value.status_code == 401

    new_token = create_access_token(
        "synthetic-user", additional_claims={"typ": token_type}
    )
    assert decode_token_subject(new_token, token_type) == "synthetic-user"


@pytest.mark.parametrize(
    ("token_type", "expiry_seconds", "signing_key"),
    [
        (TokenType.REFRESH, 60, TEST_KEY),
        (TokenType.ACCESS, -60, TEST_KEY),
        (TokenType.ACCESS, None, TEST_KEY),
        (TokenType.ACCESS, 60, "fixture-other-key-for-jwt-signatures-only"),
    ],
    ids=["wrong-type", "expired", "missing-expiry", "wrong-signature"],
)
def test_access_token_rejects_invalid_claims(token_type, expiry_seconds, signing_key):
    payload = {"sub": "synthetic-user", "typ": token_type}
    if expiry_seconds is not None:
        payload["exp"] = datetime.now(UTC) + timedelta(seconds=expiry_seconds)
    token = jwt.encode(payload, signing_key, algorithm=ALGORITHM)

    with pytest.raises(HTTPException) as error:
        decode_token_subject(token, TokenType.ACCESS)
    assert error.value.status_code == 401
