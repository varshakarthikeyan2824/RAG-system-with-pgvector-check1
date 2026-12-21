from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.types import TextContent

from src.config import get_settings


async def search_knowledge(question: str, session_token: str) -> str:
    """Call the authenticated MCP knowledge-search tool."""

    settings = get_settings()

    async with streamablehttp_client(
        settings.mcp_server_url,
        headers={"Authorization": f"Bearer {session_token}"},
        timeout=10,
        sse_read_timeout=15,
    ) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(
                "search_knowledge",
                {"question": question},
            )

    if result.isError:
        raise RuntimeError("MCP knowledge search failed.")

    answer = "\n".join(
        content.text for content in result.content if isinstance(content, TextContent)
    )

    if not answer:
        raise RuntimeError("MCP returned an empty answer.")

    return answer
