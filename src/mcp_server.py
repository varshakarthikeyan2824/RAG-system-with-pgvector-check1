import asyncio
import logging
from collections import OrderedDict
from contextvars import ContextVar
from threading import Lock
from time import monotonic

import httpx
import psycopg
import snowflake.connector
from databricks import sql
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from pydantic import BaseModel, Field

from src.ask import generate_answer
from src.config import get_settings
from src.session import SessionUser, get_session_user
from src.telemetry import configure_telemetry, trace_async_tool

# Stores the authenticated user for the current MCP request.
current_user: ContextVar[SessionUser | None] = ContextVar(
    "current_user",
    default=None,
)

logger = logging.getLogger(__name__)

MAX_OPERATIONAL_ROWS = 50
QUERY_TIMEOUT = "3000ms"

CACHE_TTL_SECONDS = 60
MAX_CACHE_ENTRIES = 100

OperationalCacheKey = tuple[str, str, str, str, str, int | None, int, tuple[int, ...]]


def _operational_cache_key(
    user: SessionUser,
    data_type: str,
    area_id: int | None,
    limit: int,
    assigned_area_ids: set[int] | None,
    source: str = "snowflake",
) -> OperationalCacheKey:
    """Build a cache key scoped to the user, source and area permissions."""

    return (
        user.user_id,
        user.tenant_id,
        user.role,
        data_type,
        source,
        area_id,
        limit,
        tuple(sorted(assigned_area_ids or set())),
    )


_operational_cache: OrderedDict[OperationalCacheKey, tuple[float, list[dict]]] = (
    OrderedDict()
)

_cache_lock = Lock()


def _get_cached_operational_data(
    key: OperationalCacheKey,
) -> list[dict] | None:
    """Return unexpired cached data, if available."""

    with _cache_lock:
        cached = _operational_cache.get(key)

        if cached is None:
            return None

        expires_at, rows = cached

        if monotonic() >= expires_at:
            del _operational_cache[key]
            return None

        _operational_cache.move_to_end(key)

        return [dict(row) for row in rows]


def _cache_operational_data(
    key: OperationalCacheKey,
    rows: list[dict],
) -> None:
    """Store a bounded, short-lived copy of query results."""

    with _cache_lock:
        _operational_cache[key] = (
            monotonic() + CACHE_TTL_SECONDS,
            [dict(row) for row in rows],
        )

        _operational_cache.move_to_end(key)

        while len(_operational_cache) > MAX_CACHE_ENTRIES:
            _operational_cache.popitem(last=False)


def _log_operational_query(
    user: SessionUser,
    data_type: str,
    area_id: int | None,
    limit: int,
    outcome: str,
    row_count: int | None = None,
    source: str = "snowflake",
) -> None:
    """Log operational query metadata without logging personal data."""

    audit_fields = {
        "event": "operational_query",
        "role": user.role,
        "data_type": data_type,
        "source": source,
        "area_id": area_id,
        "limit": limit,
        "outcome": outcome,
    }

    if row_count is not None:
        audit_fields["row_count"] = row_count

    logger.info(
        "operational_query",
        extra=audit_fields,
    )


def fetch_snowflake_outages(
    user: SessionUser,
    assigned_area_ids: set[int] | None,
    area_id: int | None,
    limit: int,
) -> list[dict]:
    """Fetch minimal outage records from Snowflake within user permissions."""

    settings = get_settings()

    account = settings.snowflake_account
    username = settings.snowflake_user
    role = settings.snowflake_role
    warehouse = settings.snowflake_warehouse
    database = settings.snowflake_database
    schema = settings.snowflake_schema
    private_key_file = settings.snowflake_private_key_file
    passphrase = settings.snowflake_private_key_passphrase

    if (
        not account
        or not username
        or not role
        or not warehouse
        or not database
        or not schema
        or not private_key_file
        or passphrase is None
    ):
        raise RuntimeError("Snowflake connection settings are incomplete.")

    connection = snowflake.connector.connect(
        account=account,
        user=username,
        role=role,
        warehouse=warehouse,
        database=database,
        schema=schema,
        private_key_file=private_key_file,
        private_key_file_pwd=passphrase.get_secret_value(),
        session_parameters={
            "STATEMENT_TIMEOUT_IN_SECONDS": 3,
        },
    )

    try:
        with connection.cursor() as cur:
            query = """
                SELECT ID, AREA_ID, STATUS, CATEGORY
                FROM WATER_RAG_SANDBOX.OPERATIONAL.OUTAGE_EVENTS
                WHERE TENANT_ID = %s
            """

            parameters: list[object] = [user.tenant_id]

            if assigned_area_ids is not None:
                permitted_areas = sorted(assigned_area_ids)

                if not permitted_areas:
                    raise PermissionError("You do not have any assigned areas.")

                placeholders = ", ".join(["%s"] * len(permitted_areas))

                query += f" AND AREA_ID IN ({placeholders})"
                parameters.extend(permitted_areas)

            if area_id is not None:
                query += " AND AREA_ID = %s"
                parameters.append(area_id)

            query += " ORDER BY ID LIMIT %s"
            parameters.append(limit)

            cur.execute(query, tuple(parameters))

            if cur.description is None:
                raise RuntimeError("Snowflake query returned no column metadata.")

            column_names = [column[0] for column in cur.description]

            return [dict(zip(column_names, row, strict=True)) for row in cur.fetchall()]

    finally:
        connection.close()


def fetch_databricks_outages(
    user: SessionUser,
    assigned_area_ids: set[int] | None,
    area_id: int | None,
    limit: int,
) -> list[dict]:
    """Fetch minimal outage records from Databricks within user permissions."""

    settings = get_settings()

    configured_host = settings.databricks_host
    client_id = settings.databricks_client_id
    client_secret_setting = settings.databricks_client_secret
    http_path = settings.databricks_http_path

    if (
        not configured_host
        or not client_id
        or client_secret_setting is None
        or not http_path
    ):
        raise RuntimeError("Databricks connection settings are incomplete.")

    host = configured_host.rstrip("/")
    client_secret = client_secret_setting.get_secret_value()

    response = httpx.post(
        f"{host}/oidc/v1/token",
        auth=(client_id, client_secret),
        data={
            "grant_type": "client_credentials",
            "scope": "sql:restricted-query",
        },
        timeout=15,
    )
    response.raise_for_status()

    access_token = response.json()["access_token"]
    connection = None

    try:
        connection = sql.connect(
            server_hostname=host.removeprefix("https://"),
            http_path=http_path,
            access_token=access_token,
        )

        with connection.cursor() as cursor:
            cursor.execute("SET STATEMENT_TIMEOUT = 5")

            query = """
                SELECT event_id, area_id, status, category
                FROM workspace.water_rag_sandbox.outage_events
                WHERE tenant_id = ?
            """

            parameters: list[object] = [user.tenant_id]

            if assigned_area_ids is not None:
                permitted_areas = sorted(assigned_area_ids)

                if not permitted_areas:
                    raise PermissionError("You do not have any assigned areas.")

                placeholders = ", ".join(["?"] * len(permitted_areas))

                query += f" AND area_id IN ({placeholders})"
                parameters.extend(permitted_areas)

            if area_id is not None:
                query += " AND area_id = ?"
                parameters.append(area_id)

            query += " ORDER BY event_id LIMIT ?"
            parameters.append(limit)

            cursor.execute(query, parameters)

            if cursor.description is None:
                raise RuntimeError("Databricks query returned no column metadata.")

            column_names = [column[0] for column in cursor.description]

            return [
                dict(zip(column_names, row, strict=True)) for row in cursor.fetchall()
            ]

    finally:
        if connection is not None:
            connection.close()

        access_token = None


def fetch_operational_data(
    user: SessionUser,
    data_type: str,
    area_id: int | None,
    limit: int,
    source: str = "snowflake",
) -> list[dict]:
    """Fetch operational records within the authenticated user's permissions."""

    settings = get_settings()

    if user.role not in {"customer", "engineer", "admin"}:
        _log_operational_query(user, data_type, area_id, limit, outcome="denied")
        raise PermissionError("Your role cannot access operational data.")

    if data_type == "crews" and user.role == "customer":
        _log_operational_query(user, data_type, area_id, limit, outcome="denied")
        raise PermissionError("Customers cannot access crew data.")

    if data_type not in {"outages", "crews"}:
        raise ValueError("Invalid operational data type.")

    if source not in {"snowflake", "databricks"}:
        raise ValueError("Source must be snowflake or databricks.")

    if data_type == "crews" and source != "snowflake":
        raise ValueError("Databricks source supports outages only.")

    if not 1 <= limit <= MAX_OPERATIONAL_ROWS:
        raise ValueError("Limit must be between 1 and 50.")

    if area_id is not None and area_id <= 0:
        raise ValueError("Area ID must be a positive integer.")

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            # Apply a transaction-local database query timeout.
            cur.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (QUERY_TIMEOUT,),
            )

            # Load the authenticated user's assigned areas first.
            assigned_area_ids = None

            if user.role != "admin":
                cur.execute(
                    """
                    SELECT area_id
                    FROM user_area_assignments
                    WHERE user_id = %s
                      AND tenant_id = %s
                    """,
                    (user.user_id, user.tenant_id),
                )

                assigned_area_ids = {row[0] for row in cur.fetchall()}

                if not assigned_area_ids:
                    _log_operational_query(
                        user,
                        data_type,
                        area_id,
                        limit,
                        outcome="denied",
                        source=source,
                    )
                    raise PermissionError("You do not have any assigned areas.")

                if area_id is not None and area_id not in assigned_area_ids:
                    _log_operational_query(
                        user,
                        data_type,
                        area_id,
                        limit,
                        outcome="denied",
                        source=source,
                    )
                    raise PermissionError("You do not have access to this area.")

            # Build a cache key using the current permission scope.
            cache_key = _operational_cache_key(
                user,
                data_type,
                area_id,
                limit,
                assigned_area_ids,
                source=source,
            )

            # Check the cache only after verifying current permissions.
            cached_rows = _get_cached_operational_data(cache_key)

            if cached_rows is not None:
                _log_operational_query(
                    user,
                    data_type,
                    area_id,
                    limit,
                    outcome="success",
                    row_count=len(cached_rows),
                    source=source,
                )
                return cached_rows

            # Fetch outage records from the selected source.
            if data_type == "outages":
                if source == "databricks":
                    rows = fetch_databricks_outages(
                        user=user,
                        assigned_area_ids=assigned_area_ids,
                        area_id=area_id,
                        limit=limit,
                    )
                else:
                    rows = fetch_snowflake_outages(
                        user=user,
                        assigned_area_ids=assigned_area_ids,
                        area_id=area_id,
                        limit=limit,
                    )

                _cache_operational_data(cache_key, rows)

                _log_operational_query(
                    user,
                    data_type,
                    area_id,
                    limit,
                    outcome="success",
                    row_count=len(rows),
                    source=source,
                )

                return rows
            else:
                query = """
                    SELECT id, parent_id, event, happened_at
                    FROM crews
                    WHERE tenant_id = %s
                """
                parameters: list[object] = [user.tenant_id]

                if assigned_area_ids is not None:
                    permitted_areas = sorted(assigned_area_ids)
                    if not permitted_areas:
                        raise PermissionError("You do not have any assigned areas.")

                    placeholders = ", ".join(["%s"] * len(permitted_areas))
                    query += f" AND parent_id IN ({placeholders})"
                    parameters.extend(permitted_areas)

                if area_id is not None:
                    query += " AND parent_id = %s"
                    parameters.append(area_id)

                query += " ORDER BY id LIMIT %s"
                parameters.append(limit)

                cur.execute(query, tuple(parameters))

                if cur.description is None:
                    raise RuntimeError("Could not read crew query result columns.")

                column_names = [column.name for column in cur.description]
                rows = [
                    dict(zip(column_names, row, strict=True)) for row in cur.fetchall()
                ]

                cache_key = _operational_cache_key(
                    user,
                    data_type,
                    area_id,
                    limit,
                    assigned_area_ids,
                    source="postgresql",
                )

                _cache_operational_data(cache_key, rows)

                _log_operational_query(
                    user,
                    data_type,
                    area_id,
                    limit,
                    outcome="success",
                    row_count=len(rows),
                    source="postgresql",
                )

                return rows


class TicketConfirmation(BaseModel):
    confirmed: bool = Field(
        description="Select true to confirm ticket creation, or false to reject."
    )


class SessionAuthMiddleware:
    """Authenticate MCP requests using existing application sessions."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode()

        if not authorization.startswith("Bearer "):
            response = JSONResponse(
                {"error": "Authentication required"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        token = authorization.removeprefix("Bearer ").strip()

        if not token:
            response = JSONResponse(
                {"error": "Authentication required"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        user = await asyncio.to_thread(get_session_user, token)

        if user is None:
            response = JSONResponse(
                {"error": "Invalid or expired session"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        context_token = current_user.set(user)

        try:
            await self.app(scope, receive, send)
        finally:
            current_user.reset(context_token)


server = FastMCP(
    name="Water Utility Knowledge Assistant",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["mcp:8001"],
    ),
)


@server.tool(
    name="search_knowledge",
    description=(
        "Read-only search of water utility knowledge documents. "
        "Uses the authenticated user's tenant and role permissions. "
        "Does not create or modify records."
    ),
)
@trace_async_tool("search_knowledge")
async def search_knowledge(question: str) -> str:
    """Search the knowledge base for an answer."""

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty.")

    if len(question) > 500:
        raise ValueError("Question cannot exceed 500 characters.")

    user = current_user.get()

    if user is None:
        raise PermissionError("Authentication required.")

    answer = await asyncio.to_thread(
        generate_answer,
        question=question,
        tenant_id=user.tenant_id,
        user_role=user.role,
    )

    return answer


@server.tool(
    name="query_operational_data",
    description=(
        "Read-only access to outage or crew operational records. "
        "Uses the authenticated user's tenant, role and area permissions. "
        "For outages, source can be 'snowflake' or 'databricks'; "
        "the default is 'snowflake'. "
        "Databricks supports outage queries only. "
        "Crews are queried from PostgreSQL using the default source. "
        "Customers can access outage information only in assigned areas. "
        "Engineers can access outage and crew information in assigned areas. "
        "Admins can access all operational records in their own tenant. "
        "Results are limited to 50 rows."
    ),
)
@trace_async_tool("query_operational_data")
async def query_operational_data(
    data_type: str,
    area_id: int | None = None,
    limit: int = 20,
    source: str = "snowflake",
) -> list[dict]:
    """Query operational records using authenticated-user permissions."""

    user = current_user.get()

    if user is None:
        raise PermissionError("Authentication required.")

    if data_type not in {"outages", "crews"}:
        raise ValueError("Data type must be outages or crews.")

    if source not in {"snowflake", "databricks"}:
        raise ValueError("Source must be snowflake or databricks.")

    if data_type == "crews" and user.role == "customer":
        raise PermissionError("Customers cannot access crew data.")

    if data_type == "crews" and source != "snowflake":
        raise ValueError("Databricks source supports outages only.")

    if not 1 <= limit <= MAX_OPERATIONAL_ROWS:
        raise ValueError("Limit must be between 1 and 50.")

    if area_id is not None and area_id <= 0:
        raise ValueError("Area ID must be a positive integer.")

    return await asyncio.to_thread(
        fetch_operational_data,
        user,
        data_type,
        area_id,
        limit,
        source,
    )


@server.tool(
    name="create_service_ticket",
    description=(
        "Create a water utility service ticket for an authenticated customer "
        "or engineer. Requires explicit user confirmation before saving."
    ),
)
@trace_async_tool("create_service_ticket")
async def create_service_ticket(
    description: str,
    category: str,
    location: str,
    ctx: Context,
) -> str:
    """Validate, confirm, and create a service ticket."""

    user = current_user.get()

    if user is None:
        raise PermissionError("Authentication required.")

    if user.role not in {"customer", "engineer"}:
        raise PermissionError("Your role cannot create service tickets.")

    description = description.strip()
    location = location.strip()
    category = category.strip()

    if not description:
        raise ValueError("Description cannot be empty.")

    if len(description) > 500:
        raise ValueError("Description cannot exceed 500 characters.")

    if not location:
        raise ValueError("Location cannot be empty.")

    if len(location) > 200:
        raise ValueError("Location cannot exceed 200 characters.")

    allowed_categories = {
        "no_water",
        "low_pressure",
        "water_leak",
        "water_quality",
        "billing",
        "other",
    }

    if category not in allowed_categories:
        raise ValueError("Invalid ticket category.")

    confirmation = await ctx.elicit(
        message=(
            "Please review this service ticket before it is created.\n"
            f"Description: {description}\n"
            f"Category: {category}\n"
            f"Location: {location}\n\n"
            "Do you want to create this ticket?"
        ),
        schema=TicketConfirmation,
    )

    if confirmation.action != "accept":
        return "Ticket creation cancelled. No ticket was saved."

    if not confirmation.data or not confirmation.data.confirmed:
        return "Ticket creation was not confirmed. No ticket was saved."

    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        ticket = conn.execute(
            """
            INSERT INTO service_tickets (
                tenant_id,
                created_by,
                description,
                category,
                location
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, status
            """,
            (
                user.tenant_id,
                user.user_id,
                description,
                category,
                location,
            ),
        ).fetchone()

    if ticket is None:
        raise RuntimeError("Ticket creation did not return a database result.")

    return f"Ticket created successfully. Ticket ID: {ticket[0]}. Status: {ticket[1]}."


# Build the protected MCP HTTP application.
configure_telemetry("water-rag-mcp")
HTTPXClientInstrumentor().instrument()

app = OpenTelemetryMiddleware(SessionAuthMiddleware(server.streamable_http_app()))

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8001,
    )
