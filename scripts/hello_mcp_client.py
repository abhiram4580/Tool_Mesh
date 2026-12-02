import asyncio
import sys

from mcp import Client, StdioServerParameters

# Use sys.executable so the server subprocess inherits this exact .venv.
HELLO_SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "toolmesh.servers.hello_server"],
)


def extract_text(content: list) -> str:
    """Pull readable text out of MCP tool response blocks."""
    parts = [block.text for block in content if hasattr(block, "text")]
    return "\n".join(parts)


async def main() -> None:
    async with Client(HELLO_SERVER) as client:
        tools_result = await client.list_tools()
        print("Available tools:")
        for tool in tools_result.tools:
            print(f"  - {tool.name}: {tool.description}")

        ping_result = await client.call_tool("ping")
        print(f"\nping() -> {extract_text(ping_result.content)}")

        greet_result = await client.call_tool("greet", {"name": "ToolMesh"})
        print(f"greet('ToolMesh') -> {extract_text(greet_result.content)}")


if __name__ == "__main__":
    asyncio.run(main())
