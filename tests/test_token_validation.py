from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException

from src import token_validation


class FakeJWKSClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key="test-signing-key")


@pytest.fixture
def entra_settings(monkeypatch):
    settings = SimpleNamespace(
        entra_tenant_id="test-tenant-id",
        entra_api_audience="api://test-client-id",
        entra_api_scope="api://test-client-id/access_as_user",
        entra_authority="https://login.microsoftonline.com/test-tenant-id",
    )
    monkeypatch.setattr(token_validation, "get_settings", lambda: settings)
    return settings


def test_valid_access_token_returns_claims(monkeypatch, entra_settings):
    expected_claims = {
        "tid": "test-tenant-id",
        "oid": "test-user-id",
        "aud": "api://test-client-id",
        "scp": "access_as_user",
    }

    def fake_decode(token, key, **kwargs):
        assert token == "test-token"
        assert key == "test-signing-key"
        assert kwargs["algorithms"] == ["RS256"]
        assert kwargs["audience"] == "api://test-client-id"
        assert kwargs["issuer"] == (
            "https://login.microsoftonline.com/test-tenant-id/v2.0"
        )
        return expected_claims

    monkeypatch.setattr(token_validation.jwt, "decode", fake_decode)

    claims = token_validation.validate_access_token(
        "test-token",
        jwks_client=FakeJWKSClient(),
    )

    assert claims == expected_claims


def test_missing_entra_configuration_returns_503(monkeypatch):
    settings = SimpleNamespace(
        entra_tenant_id=None,
        entra_api_audience=None,
        entra_authority=None,
    )
    monkeypatch.setattr(token_validation, "get_settings", lambda: settings)

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token("test-token")

    assert exc_info.value.status_code == 503


def test_expired_token_is_rejected(monkeypatch, entra_settings):
    def fake_decode(*args, **kwargs):
        raise jwt.ExpiredSignatureError("Token has expired")

    monkeypatch.setattr(token_validation.jwt, "decode", fake_decode)

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token(
            "expired-token",
            jwks_client=FakeJWKSClient(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.headers["WWW-Authenticate"] == "Bearer"


def test_wrong_tenant_is_rejected(monkeypatch, entra_settings):
    monkeypatch.setattr(
        token_validation.jwt,
        "decode",
        lambda *args, **kwargs: {
            "tid": "another-tenant-id",
            "oid": "test-user-id",
            "scp": "access_as_user",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token(
            "test-token",
            jwks_client=FakeJWKSClient(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid Microsoft tenant"


def test_empty_user_object_id_is_rejected(monkeypatch, entra_settings):
    monkeypatch.setattr(
        token_validation.jwt,
        "decode",
        lambda *args, **kwargs: {
            "tid": "test-tenant-id",
            "oid": "",
            "scp": "access_as_user",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token(
            "test-token",
            jwks_client=FakeJWKSClient(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid Microsoft user identity"


def test_missing_delegated_scope_is_rejected(monkeypatch, entra_settings):
    monkeypatch.setattr(
        token_validation.jwt,
        "decode",
        lambda *args, **kwargs: {
            "tid": "test-tenant-id",
            "oid": "test-user-id",
            "aud": "api://test-client-id",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token(
            "test-token",
            jwks_client=FakeJWKSClient(),
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Required Microsoft delegated scope is missing"


def test_missing_scope_configuration_returns_503(entra_settings):
    entra_settings.entra_api_scope = None

    with pytest.raises(HTTPException) as exc_info:
        token_validation.validate_access_token("test-token")

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == ("Microsoft Entra authentication is not configured")
