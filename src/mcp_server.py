import asyncio
from contextvars import ContextVar

import psycopg
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel, Field

from src.ask import generate_answer
from src.config import get_settings
from src.session import SessionUser, get_session_user

# Stores the authenticated user for the current MCP request.
current_user: ContextVar[SessionUser | None] = ContextVar(
    "current_user",
    default=None,
)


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
)


@server.tool(
    name="search_knowledge",
    description=(
        "Read-only search of water utility knowledge documents. "
        "Uses the authenticated user's tenant and role permissions. "
        "Does not create or modify records."
    ),
)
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
    name="create_service_ticket",
    description=(
        "Create a water utility service ticket for an authenticated customer "
        "or engineer. Requires explicit user confirmation before saving."
    ),
)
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
app = SessionAuthMiddleware(server.streamable_http_app())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8001,
    )
