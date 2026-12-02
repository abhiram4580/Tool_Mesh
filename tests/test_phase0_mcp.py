import asyncio
import sys

from mcp import Client, StdioServerParameters

SERVER_PARAMS = StdioServerParameters(
    command=sys.executable,
    args=["-m", "toolmesh.servers.hello_server"],
)


def _text(content: list) -> str:
    return "\n".join(block.text for block in content if hasattr(block, "text"))


def test_hello_server_exposes_tools_and_schema() -> None:
    async def run() -> None:
        async with Client(SERVER_PARAMS) as client:
            result = await client.list_tools()
            tools_by_name = {tool.name: tool for tool in result.tools}

            assert set(tools_by_name) == {"ping", "greet"}
            assert "name" in tools_by_name["greet"].input_schema["properties"]

    asyncio.run(run())


def test_hello_server_executes_tools_over_stdio() -> None:
    async def run() -> None:
        async with Client(SERVER_PARAMS) as client:
            ping_res = await client.call_tool("ping")
            assert not ping_res.is_error
            assert _text(ping_res.content) == "pong"

            greet_res = await client.call_tool("greet", {"name": "Ada"})
            assert not greet_res.is_error
            assert _text(greet_res.content) == "Hello, Ada! Welcome to ToolMesh."

    asyncio.run(run())
