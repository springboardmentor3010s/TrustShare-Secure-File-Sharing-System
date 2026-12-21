from datetime import timedelta

import pytest

from app.core.exceptions import AuthenticationError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_password_strength,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    raw = "StrongPass#2026"
    hashed = hash_password(raw)
    assert hashed != raw
    assert hashed.startswith("$2")
    assert verify_password(raw, hashed) is True
    assert verify_password("WrongPass#2026", hashed) is False


def test_password_strength_validation() -> None:
    validate_password_strength("ValidPass!99")
    for weak in ["short1!", "alllowercase1!", "ALLUPPERCASE1!", "NoDigitsHere!", "NoSpecialChar1"]:
        with pytest.raises(ValidationError):
            validate_password_strength(weak)


def test_jwt_generation_and_expiration() -> None:
    token, jti, expires_in = create_access_token("user-123", "Employee", "alice@example.com")
    assert expires_in > 0
    payload = decode_token(token, expected_type="access")
    assert payload["sub"] == "user-123"
    assert payload["jti"] == jti
    assert payload["role"] == "Employee"

    expired_token, _, _ = create_access_token(
        "user-123", "Employee", "alice@example.com", expires_delta=timedelta(seconds=-5)
    )
    with pytest.raises(AuthenticationError):
        decode_token(expired_token, expected_type="access")


def test_refresh_token_type_isolation() -> None:
    refresh_token, _, _ = create_refresh_token("user-123")
    with pytest.raises(AuthenticationError):
        decode_token(refresh_token, expected_type="access")
    payload = decode_token(refresh_token, expected_type="refresh")
    assert payload["sub"] == "user-123"
    assert payload["type"] == "refresh"
