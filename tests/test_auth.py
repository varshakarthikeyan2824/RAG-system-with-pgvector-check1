from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from src import auth


def test_get_user_by_entra_identity(monkeypatch):
    mock_conn = MagicMock()
    mock_connection = mock_conn.__enter__
    mock_connection.return_value.execute.return_value.fetchone.return_value = (
        "u_cust",
        "water_company_A",
        "customer",
    )

    monkeypatch.setattr(auth.psycopg, "connect", lambda url: mock_conn)

    user = auth.get_user_by_entra_identity("entra-tenant-123", "entra-user-456")

    assert user == {
        "user_id": "u_cust",
        "tenant_id": "water_company_A",
        "role": "customer",
    }

    mock_connection.return_value.execute.assert_called_once()
    assert mock_connection.return_value.execute.call_args.args[1] == (
        "entra-tenant-123",
        "entra-user-456",
    )


def test_get_user_by_unknown_entra_identity(monkeypatch):
    mock_conn = MagicMock()
    mock_connection = mock_conn.__enter__
    mock_connection.return_value.execute.return_value.fetchone.return_value = None
    monkeypatch.setattr(auth.psycopg, "connect", lambda url: mock_conn)

    with pytest.raises(HTTPException) as exc_info:
        auth.get_user_by_entra_identity("unknown-tenant", "unknown-user")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Microsoft account is not registered"
