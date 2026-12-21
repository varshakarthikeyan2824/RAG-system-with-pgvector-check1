import secrets

import psycopg
from fastapi import Header, HTTPException, status

from src.config import get_settings


def require_service_key(x_service_key: str = Header(default="")):
    expected = get_settings().service_api_key.get_secret_value()
    if not secrets.compare_digest(x_service_key, expected):
        raise HTTPException(status_code=401, detail="Unauthorised")


def get_user_by_entra_identity(
    entra_tenant_id: str,
    entra_object_id: str,
):
    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        user = conn.execute(
            """
            SELECT u.user_id, u.tenant_id, u.role
            FROM entra_identities e
            JOIN users u ON u.user_id = e.user_id
            WHERE e.entra_tenant_id = %s
              AND e.entra_object_id = %s
            """,
            (entra_tenant_id, entra_object_id),
        ).fetchone()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Microsoft account is not registered",
        )

    return {
        "user_id": user[0],
        "tenant_id": user[1],
        "role": user[2],
    }


def get_user_by_id(user_id: str):
    """Return a registered application user by ID."""
    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        user = conn.execute(
            """
            SELECT user_id, tenant_id, role
            FROM users
            WHERE user_id = %s
            """,
            (user_id,),
        ).fetchone()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Development test user is not registered",
        )

    return {
        "user_id": user[0],
        "tenant_id": user[1],
        "role": user[2],
    }
