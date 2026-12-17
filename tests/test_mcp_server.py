import asyncio
import json
import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

import src.mcp_server as mcp_server
from src.logging_config import JSONFormatter
from src.session import SessionUser


def create_test_app():
    async def identity(request):
        user = mcp_server.current_user.get()
        return JSONResponse(
            {
                "user_id": user.user_id,
                "tenant_id": user.tenant_id,
                "role": user.role,
            }
        )

    inner_app = Starlette(routes=[Route("/", identity)])
    return mcp_server.SessionAuthMiddleware(inner_app)


def test_mcp_rejects_missing_token():
    client = TestClient(create_test_app())

    response = client.get("/")

    assert response.status_code == 401
    assert response.json()["error"] == "Authentication required"


def test_mcp_rejects_invalid_token(monkeypatch):
    def fake_get_session_user(token):
        assert token == "invalid-token"
        return None

    monkeypatch.setattr(mcp_server, "get_session_user", fake_get_session_user)
    client = TestClient(create_test_app())

    response = client.get(
        "/",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"] == "Invalid or expired session"


def test_mcp_authenticates_valid_token(monkeypatch):
    expected_user = SessionUser(
        "u_eng",
        "water_company_A",
        "engineer",
    )

    def fake_get_session_user(token):
        assert token == "valid-token"
        return expected_user

    monkeypatch.setattr(mcp_server, "get_session_user", fake_get_session_user)

    client = TestClient(create_test_app())

    response = client.get(
        "/",
        headers={"Authorization": "Bearer valid-token"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "u_eng",
        "tenant_id": "water_company_A",
        "role": "engineer",
    }


def test_search_knowledge_uses_authenticated_user(monkeypatch):
    expected_user = SessionUser(
        "u_eng",
        "water_company_A",
        "engineer",
    )

    calls = []

    def fake_generate_answer(**kwargs):
        calls.append(kwargs)
        return "Two active outages were found."

    monkeypatch.setattr(mcp_server, "generate_answer", fake_generate_answer)

    token = mcp_server.current_user.set(expected_user)

    try:
        answer = asyncio.run(mcp_server.search_knowledge("Which outages are active?"))
    finally:
        mcp_server.current_user.reset(token)

    assert answer == "Two active outages were found."
    assert calls == [
        {
            "question": "Which outages are active?",
            "tenant_id": "water_company_A",
            "user_role": "engineer",
        }
    ]


def test_search_knowledge_rejects_empty_question():
    with pytest.raises(ValueError, match="cannot be empty"):
        asyncio.run(mcp_server.search_knowledge("   "))


def test_search_knowledge_rejects_long_question():
    with pytest.raises(ValueError, match="500 characters"):
        asyncio.run(mcp_server.search_knowledge("a" * 501))


def test_search_knowledge_rejects_missing_user():
    token = mcp_server.current_user.set(None)

    try:
        with pytest.raises(PermissionError, match="Authentication required"):
            asyncio.run(mcp_server.search_knowledge("Test question"))
    finally:
        mcp_server.current_user.reset(token)


def make_confirmation_context(action="accept", confirmed=True):
    """Create a fake MCP elicitation response for testing."""

    async def elicit(message, schema):
        if action == "accept":
            data = schema(confirmed=confirmed)
        else:
            data = None

        return SimpleNamespace(
            action=action,
            data=data,
        )

    return SimpleNamespace(elicit=elicit)


@pytest.mark.parametrize("role", ["customer", "engineer"])
def test_customer_and_engineer_can_create_ticket(monkeypatch, role):
    expected_user = SessionUser(
        "test_user",
        "water_company_A",
        role,
    )

    calls = []

    class FakeCursor:
        def fetchone(self):
            return (101, "open")

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, params):
            calls.append((query, params))
            return FakeCursor()

    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        lambda url: FakeConnection(),
    )

    monkeypatch.setattr(
        mcp_server,
        "get_settings",
        lambda: SimpleNamespace(database_url="test-database"),
    )

    token = mcp_server.current_user.set(expected_user)

    try:
        result = asyncio.run(
            mcp_server.create_service_ticket(
                description="No water supply",
                category="no_water",
                location="Area 48",
                ctx=make_confirmation_context(),
            )
        )
    finally:
        mcp_server.current_user.reset(token)

    assert result == "Ticket created successfully. Ticket ID: 101. Status: open."
    assert len(calls) == 1
    assert calls[0][1] == (
        "water_company_A",
        "test_user",
        "No water supply",
        "no_water",
        "Area 48",
    )


@pytest.mark.parametrize("action", ["decline", "cancel"])
def test_rejected_or_cancelled_confirmation_does_not_create_ticket(monkeypatch, action):
    def unexpected_connect(url):
        pytest.fail("Database must not be accessed without confirmation.")

    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        unexpected_connect,
    )

    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        result = asyncio.run(
            mcp_server.create_service_ticket(
                description="No water supply",
                category="no_water",
                location="Area 48",
                ctx=make_confirmation_context(action=action),
            )
        )
    finally:
        mcp_server.current_user.reset(token)

    assert "No ticket was saved" in result


def test_false_confirmation_does_not_create_ticket(monkeypatch):
    def unexpected_connect(url):
        pytest.fail("Database must not be accessed when confirmation is false.")

    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        unexpected_connect,
    )

    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        result = asyncio.run(
            mcp_server.create_service_ticket(
                description="No water supply",
                category="no_water",
                location="Area 48",
                ctx=make_confirmation_context(confirmed=False),
            )
        )
    finally:
        mcp_server.current_user.reset(token)

    assert "No ticket was saved" in result


def test_unauthorized_role_cannot_create_ticket():
    token = mcp_server.current_user.set(
        SessionUser("u_admin", "water_company_A", "admin")
    )

    try:
        with pytest.raises(PermissionError, match="cannot create"):
            asyncio.run(
                mcp_server.create_service_ticket(
                    description="No water",
                    category="no_water",
                    location="Area 48",
                    ctx=make_confirmation_context(),
                )
            )
    finally:
        mcp_server.current_user.reset(token)


def test_ticket_creation_rejects_missing_user():
    token = mcp_server.current_user.set(None)

    try:
        with pytest.raises(PermissionError, match="Authentication required"):
            asyncio.run(
                mcp_server.create_service_ticket(
                    description="No water",
                    category="no_water",
                    location="Area 48",
                    ctx=make_confirmation_context(),
                )
            )
    finally:
        mcp_server.current_user.reset(token)


@pytest.mark.parametrize(
    ("description", "category", "location", "error"),
    [
        ("", "no_water", "Area 48", "Description cannot be empty"),
        ("No water", "invalid", "Area 48", "Invalid ticket category"),
        ("No water", "no_water", "", "Location cannot be empty"),
        ("x" * 501, "no_water", "Area 48", "500 characters"),
        ("No water", "no_water", "x" * 201, "200 characters"),
    ],
)
def test_ticket_creation_validates_inputs(description, category, location, error):
    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        with pytest.raises(ValueError, match=error):
            asyncio.run(
                mcp_server.create_service_ticket(
                    description=description,
                    category=category,
                    location=location,
                    ctx=make_confirmation_context(),
                )
            )
    finally:
        mcp_server.current_user.reset(token)


def test_operational_query_requires_authenticated_user():
    token = mcp_server.current_user.set(None)

    try:
        with pytest.raises(PermissionError, match="Authentication required"):
            asyncio.run(mcp_server.query_operational_data(data_type="outages"))
    finally:
        mcp_server.current_user.reset(token)


def test_customer_can_query_operational_outages(monkeypatch):
    user = SessionUser("u_cust", "water_company_A", "customer")
    calls = []

    def fake_fetch(user, data_type, area_id, limit, source="snowflake"):
        calls.append((user, data_type, area_id, limit))
        return [{"id": 1, "status": "active"}]

    monkeypatch.setattr(
        mcp_server,
        "fetch_operational_data",
        fake_fetch,
        raising=False,
    )

    token = mcp_server.current_user.set(user)

    try:
        result = asyncio.run(mcp_server.query_operational_data(data_type="outages"))
    finally:
        mcp_server.current_user.reset(token)

    assert result == [{"id": 1, "status": "active"}]
    assert calls == [(user, "outages", None, 20)]


def test_customer_cannot_query_crew_data():
    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        with pytest.raises(PermissionError, match="crew"):
            asyncio.run(mcp_server.query_operational_data(data_type="crews"))
    finally:
        mcp_server.current_user.reset(token)


def test_engineer_can_query_crew_data(monkeypatch):
    user = SessionUser("u_eng", "water_company_A", "engineer")
    calls = []

    def fake_fetch(user, data_type, area_id, limit, source="snowflake"):
        calls.append((user, data_type, area_id, limit))
        return []

    monkeypatch.setattr(
        mcp_server,
        "fetch_operational_data",
        fake_fetch,
        raising=False,
    )

    token = mcp_server.current_user.set(user)

    try:
        asyncio.run(mcp_server.query_operational_data(data_type="crews"))
    finally:
        mcp_server.current_user.reset(token)

    assert calls == [(user, "crews", None, 20)]


def test_admin_can_query_tenant_operational_data(monkeypatch):
    user = SessionUser("u_admin", "water_company_A", "admin")
    calls = []

    def fake_fetch(user, data_type, area_id, limit, source="snowflake"):
        calls.append((user, data_type, area_id, limit))
        return []

    monkeypatch.setattr(
        mcp_server,
        "fetch_operational_data",
        fake_fetch,
        raising=False,
    )

    token = mcp_server.current_user.set(user)

    try:
        asyncio.run(mcp_server.query_operational_data(data_type="outages"))
    finally:
        mcp_server.current_user.reset(token)

    assert calls == [(user, "outages", None, 20)]


class FakeAssignmentCursor:
    def __init__(self, assigned_rows):
        self.assigned_rows = assigned_rows
        self.executed_queries = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, query, params=None):
        self.executed_queries.append(query)

    def fetchall(self):
        return self.assigned_rows


class FakeAssignmentConnection:
    def __init__(self, assigned_rows):
        self.fake_cursor = FakeAssignmentCursor(assigned_rows)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def cursor(self):
        return self.fake_cursor


def test_customer_cannot_query_unassigned_area(monkeypatch):
    user = SessionUser("u_cust", "water_company_A", "customer")
    connection = FakeAssignmentConnection([(1,), (2,), (3,)])

    monkeypatch.setattr(
        mcp_server,
        "get_settings",
        lambda: SimpleNamespace(database_url="test://database"),
    )
    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        lambda _: connection,
    )

    with pytest.raises(PermissionError, match="access to this area"):
        mcp_server.fetch_operational_data(
            user=user,
            data_type="outages",
            area_id=41,
            limit=20,
        )

    assert len(connection.fake_cursor.executed_queries) == 2


def test_user_without_assigned_areas_is_rejected(monkeypatch):
    user = SessionUser("u_cust", "water_company_A", "customer")
    connection = FakeAssignmentConnection([])

    monkeypatch.setattr(
        mcp_server,
        "get_settings",
        lambda: SimpleNamespace(database_url="test://database"),
    )
    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        lambda _: connection,
    )

    with pytest.raises(PermissionError, match="You do not have any assigned areas."):
        mcp_server.fetch_operational_data(
            user=user,
            data_type="outages",
            area_id=None,
            limit=20,
        )

    assert len(connection.fake_cursor.executed_queries) == 2


def test_operational_query_rejects_invalid_area_id():
    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        with pytest.raises(ValueError, match="positive integer"):
            asyncio.run(
                mcp_server.query_operational_data(
                    data_type="outages",
                    area_id=0,
                )
            )
    finally:
        mcp_server.current_user.reset(token)


def test_operational_query_rejects_limit_above_maximum():
    token = mcp_server.current_user.set(
        SessionUser("u_cust", "water_company_A", "customer")
    )

    try:
        with pytest.raises(ValueError, match="between 1 and 50"):
            asyncio.run(
                mcp_server.query_operational_data(
                    data_type="outages",
                    limit=51,
                )
            )
    finally:
        mcp_server.current_user.reset(token)


def test_operational_cache_key_is_scoped_to_user_and_assignments():
    user1 = SessionUser("u_cust", "water_company_A", "customer")
    user2 = SessionUser("u_other", "water_company_A", "customer")

    key1 = mcp_server._operational_cache_key(user1, "outages", None, 20, {1, 2, 3})
    key2 = mcp_server._operational_cache_key(user2, "outages", None, 20, {1, 2, 3})
    key3 = mcp_server._operational_cache_key(user1, "outages", None, 20, {1, 2})

    assert key1 != key2
    assert key1 != key3


def test_operational_cache_returns_stored_data():
    mcp_server._operational_cache.clear()

    user = SessionUser("u_cust", "water_company_A", "customer")
    key = mcp_server._operational_cache_key(user, "outages", None, 20, {1, 2})
    rows = [{"id": 1, "area_id": 1}]

    mcp_server._cache_operational_data(key, rows)

    cached_rows = mcp_server._get_cached_operational_data(key)

    assert cached_rows == rows
    assert cached_rows is not rows
    assert cached_rows[0] is not rows[0]

    mcp_server._operational_cache.clear()


def test_operational_cache_rejects_expired_data(monkeypatch):
    mcp_server._operational_cache.clear()

    user = SessionUser("u_cust", "water_company_A", "customer")
    key = mcp_server._operational_cache_key(user, "outages", None, 20, {1, 2})

    monkeypatch.setattr(mcp_server, "monotonic", lambda: 100)
    mcp_server._cache_operational_data(key, [{"id": 1}])

    monkeypatch.setattr(mcp_server, "monotonic", lambda: 161)

    assert mcp_server._get_cached_operational_data(key) is None

    mcp_server._operational_cache.clear()


def test_cached_data_does_not_bypass_updated_area_permissions(monkeypatch):
    user = SessionUser("u_cust", "water_company_A", "customer")

    # The user previously had access to areas 1, 2 and 3.
    old_key = mcp_server._operational_cache_key(
        user,
        "outages",
        3,
        20,
        {1, 2, 3},
    )

    mcp_server._operational_cache.clear()
    mcp_server._cache_operational_data(
        old_key,
        [{"id": 10, "area_id": 3}],
    )

    # The latest database assignments no longer include area 3.
    connection = FakeAssignmentConnection([(1,), (2,)])

    monkeypatch.setattr(
        mcp_server,
        "get_settings",
        lambda: SimpleNamespace(database_url="test://database"),
    )
    monkeypatch.setattr(
        mcp_server.psycopg,
        "connect",
        lambda _: connection,
    )

    with pytest.raises(PermissionError, match="access to this area"):
        mcp_server.fetch_operational_data(
            user=user,
            data_type="outages",
            area_id=3,
            limit=20,
        )

    # Only timeout setup and assignment lookup should execute.
    assert len(connection.fake_cursor.executed_queries) == 2

    mcp_server._operational_cache.clear()


def test_operational_query_audit_log_records_metadata(caplog):
    user = SessionUser("u_cust", "water_company_A", "customer")

    with caplog.at_level(logging.INFO, logger=mcp_server.logger.name):
        mcp_server._log_operational_query(
            user=user,
            data_type="outages",
            area_id=10,
            limit=20,
            outcome="success",
            row_count=5,
        )

    records = [
        record for record in caplog.records if record.message == "operational_query"
    ]

    assert len(records) == 1

    record = records[0]
    assert record.event == "operational_query"
    assert record.role == "customer"
    assert record.data_type == "outages"
    assert record.area_id == 10
    assert record.limit == 20
    assert record.outcome == "success"
    assert record.row_count == 5

    assert not hasattr(record, "user_id")
    assert not hasattr(record, "tenant_id")


def test_json_formatter_includes_only_approved_audit_fields(monkeypatch):
    monkeypatch.setattr(
        "src.pii_guard._presidio_matches",
        lambda text: [],
    )
    record = logging.LogRecord(
        name="src.mcp_server",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="operational_query",
        args=(),
        exc_info=None,
    )

    record.user_id = "u_cust"
    record.tenant_id = "water_company_A"
    record.role = "customer"
    record.data_type = "outages"
    record.area_id = None
    record.limit = 20
    record.outcome = "success"
    record.row_count = 5
    record.event = "operational_query"

    # This field must not appear in the formatted output.
    record.secret_token = "sensitive-token"

    formatted = JSONFormatter().format(record)
    log_data = json.loads(formatted)

    assert log_data["event"] == "operational_query"
    assert log_data["role"] == "customer"
    assert log_data["data_type"] == "outages"
    assert log_data["area_id"] is None
    assert log_data["outcome"] == "success"

    assert "user_id" not in log_data
    assert "tenant_id" not in log_data
    assert "secret_token" not in log_data
    assert "sensitive-token" not in formatted


def test_json_formatter_redacts_pii_in_audit_fields(monkeypatch):
    monkeypatch.setattr(
        "src.pii_guard._presidio_matches",
        lambda text: [],
    )

    record = logging.LogRecord(
        name="src.mcp_server",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="operational_query",
        args=(),
        exc_info=None,
    )
    record.user_id = "alice@example.com"

    formatted = JSONFormatter().format(record)
    log_data = json.loads(formatted)

    assert "alice@example.com" not in formatted
    assert "user_id" not in log_data


def test_json_formatter_redacts_email(monkeypatch):
    from src.logging_config import JSONFormatter

    monkeypatch.setattr(
        "src.pii_guard._presidio_matches",
        lambda text: [],
    )

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Contact alice@example.com",
        args=(),
        exc_info=None,
    )

    formatted = JSONFormatter().format(record)
    log_data = json.loads(formatted)

    assert "alice@example.com" not in formatted
    assert "[EMAIL_ADDRESS]" in log_data["message"]


def test_json_formatter_redacts_phone(monkeypatch):
    from src.logging_config import JSONFormatter

    monkeypatch.setattr(
        "src.pii_guard._presidio_matches",
        lambda text: [],
    )

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Call +1 415 555 0132",
        args=(),
        exc_info=None,
    )

    formatted = JSONFormatter().format(record)
    log_data = json.loads(formatted)

    assert "+1 415 555 0132" not in formatted
    assert "[PHONE_NUMBER]" in log_data["message"]


def test_json_formatter_fails_closed(monkeypatch):
    from src.logging_config import JSONFormatter, PIIAnalysisError

    def fail_analysis(text):
        raise PIIAnalysisError("Analyzer unavailable")

    monkeypatch.setattr(
        "src.pii_guard.redact_pii",
        fail_analysis,
    )

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Private information: alice@example.com",
        args=(),
        exc_info=None,
    )

    formatted = JSONFormatter().format(record)

    assert "alice@example.com" not in formatted
    assert "[LOG MESSAGE REDACTED: PII ANALYSIS UNAVAILABLE]" in formatted
