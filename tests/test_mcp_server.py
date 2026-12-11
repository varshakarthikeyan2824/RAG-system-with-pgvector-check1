import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

import src.mcp_server as mcp_server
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
