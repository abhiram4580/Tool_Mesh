from mcp.server import MCPServer

# In stdio mode, stdout carries JSON-RPC frames—never use print() in server code.
mcp = MCPServer("hello-toolmesh")


@mcp.tool()
def ping() -> str:
    """Health check tool that replies with 'pong'."""
    return "pong"


@mcp.tool()
def greet(name: str) -> str:
    """Return a friendly greeting for the given name."""
    return f"Hello, {name}! Welcome to ToolMesh."


if __name__ == "__main__":
    mcp.run(transport="stdio")
