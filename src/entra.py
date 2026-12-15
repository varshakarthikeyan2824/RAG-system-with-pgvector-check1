from datetime import datetime, timedelta, timezone

import msal
import psycopg
from psycopg.types.json import Jsonb

from src.config import get_settings


def get_msal_client():
    settings = get_settings()

    required_settings = {
        "tenant_id": settings.entra_tenant_id,
        "client_id": settings.entra_client_id,
        "client_secret": settings.entra_client_secret,
        "redirect_uri": settings.entra_redirect_uri,
        "api_scope": settings.entra_api_scope,
    }

    missing = [
        name
        for name, value in required_settings.items()
        if not value or (name == "client_secret" and not value.get_secret_value())
    ]

    if missing:
        raise RuntimeError(
            "Microsoft Entra configuration is incomplete: " + ", ".join(missing)
        )

    return msal.ConfidentialClientApplication(
        client_id=settings.entra_client_id,
        authority=settings.entra_authority,
        client_credential=settings.entra_client_secret.get_secret_value(),
    )


def start_auth_code_flow():
    settings = get_settings()
    client = get_msal_client()

    return client.initiate_auth_code_flow(
        scopes=[settings.entra_api_scope],
        redirect_uri=settings.entra_redirect_uri,
    )


def save_auth_flow(flow: dict):
    settings = get_settings()

    state = flow.get("state")
    if not state:
        raise ValueError("MSAL authentication flow has no state")

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    with psycopg.connect(settings.database_url) as conn:
        conn.execute("DELETE FROM entra_auth_flows WHERE expires_at <= NOW()")

        conn.execute(
            """
            INSERT INTO entra_auth_flows (state, flow_data, expires_at)
            VALUES (%s, %s, %s)
            """,
            (state, Jsonb(flow), expires_at),
        )


def consume_auth_flow(state: str):
    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        result = conn.execute(
            """
            DELETE FROM entra_auth_flows
            WHERE state = %s
              AND expires_at > NOW()
            RETURNING flow_data
            """,
            (state,),
        ).fetchone()

    if not result:
        return None

    return result[0]
