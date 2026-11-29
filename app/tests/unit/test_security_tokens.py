import pytest

import jwt
from app.core.security import create_access_token, create_refresh_token, decode_token


def test_access_token_roundtrip() -> None:
    token = create_access_token(subject="user-123")

    payload = decode_token(token)

    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"
    assert "jti" in payload


def test_refresh_token_roundtrip() -> None:
    token = create_refresh_token(subject="user-123")

    payload = decode_token(token)

    assert payload["sub"] == "user-123"
    assert payload["type"] == "refresh"


def test_access_and_refresh_tokens_have_different_jti() -> None:
    access = decode_token(create_access_token(subject="user-123"))
    refresh = decode_token(create_refresh_token(subject="user-123"))

    assert access["jti"] != refresh["jti"]


def test_tampered_token_fails_to_decode() -> None:
    token = create_access_token(subject="user-123")

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token + "tampered")
