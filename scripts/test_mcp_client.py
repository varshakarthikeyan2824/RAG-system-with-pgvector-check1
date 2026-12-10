import asyncio
from getpass import getpass

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.types import ElicitResult
from html.parser import HTMLParser

API_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"

class CSRFTokenParser(HTMLParser):
    """Extract the CSRF token from the login page."""

    def __init__(self):
        super().__init__()
        self.token = None

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            attributes = dict(attrs)
            if attributes.get("id") == "csrf_token":
                self.token = attributes.get("value")

async def elicitation_callback(context, params):
    """Ask the user to explicitly confirm ticket creation."""

    print("\n--- Ticket confirmation ---")
    print(params.message)

    if getattr(params, "mode", None) != "form":
        print("Unsupported confirmation format. Rejecting request.")
        return ElicitResult(action="decline")

    answer = input("\nType CREATE to confirm ticket creation: ").strip()

    if answer == "CREATE":
        return ElicitResult(
            action="accept",
            content={"confirmed": True},
        )

    return ElicitResult(action="decline")


async def main():
    user_id = input("User ID: ")
    password = getpass("Password: ")
    question = input("Knowledge question: ")

        # Establish a browser-style session and obtain the CSRF token.
    async with httpx.AsyncClient() as client:
        page = await client.get(f"{API_URL}/knowledge")

        if page.status_code != 401:
            raise RuntimeError(
                f"Expected login page (401), received {page.status_code}"
            )

        parser = CSRFTokenParser()
        parser.feed(page.text)

        if not parser.token:
            raise RuntimeError("Could not find CSRF token in login page.")

        # Log in using the CSRF token.
        response = await client.post(
            f"{API_URL}/login",
            json={
                "user_id": user_id,
                "password": password,
            },
            headers={"X-CSRF-Token": parser.token},
        )
        response.raise_for_status()

        # Obtain the session cookie for the MCP connection.
        token = client.cookies.get("auth_session")

        if not token:
            raise RuntimeError("Login succeeded but session cookie was missing.")

    print("\nLogin successful.")

    # Connect to the MCP server using the session token.
    async with streamablehttp_client(
        MCP_URL,
        headers={"Authorization": f"Bearer {token}"},
    ) as (read_stream, write_stream, _):
        async with ClientSession(
            read_stream,
            write_stream,
            elicitation_callback=elicitation_callback,
        ) as session:
            await session.initialize()

            print("\nConnected to MCP server.")

            # Discover available tools.
            tools = await session.list_tools()

            print("\nAvailable MCP tools:")
            for tool in tools.tools:
                print(f"- {tool.name}: {tool.description}")

            # Call the Knowledge Assistant tool.
            result = await session.call_tool(
                "search_knowledge",
                arguments={"question": question},
            )

            print("\nKnowledge Assistant response:")
            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text)

            if result.isError:
                print("\nThe MCP tool returned an error.")

            # Ask whether to test ticket creation.
            create_ticket = (
                input("\nDo you want to test ticket creation? (yes/no): ")
                .strip()
                .lower()
            )

            if create_ticket == "yes":
                description = input("Ticket description: ")
                category = input(
                    "Category (no_water, low_pressure, water_leak, "
                    "water_quality, billing, other): "
                )
                location = input("Location: ")

                ticket_result = await session.call_tool(
                    "create_service_ticket",
                    arguments={
                        "description": description,
                        "category": category,
                        "location": location,
                    },
                )

                print("\nTicket tool response:")
                for item in ticket_result.content:
                    if hasattr(item, "text"):
                        print(item.text)

                if ticket_result.isError:
                    print("\nThe ticket tool returned an error.")


if __name__ == "__main__":
    asyncio.run(main())
