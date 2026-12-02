# Phase 0: Setup and MCP Basics

> **Status:** Completed (`mcp==2.3.0`, `pytest==9.2.0` passing).

## 1. Goal and What I Will Learn

### Goal
Set up a clean, reproducible Python project layout for **ToolMesh** using `uv`, put secret-safety guardrails in place (`.gitignore`, `.env.example`), and build a minimal "hello-world" **MCP server** and **MCP client** that talk to each other over `stdio` using the official MCP Python SDK (`mcp` v2.x).

### What I Will Learn
- How to structure a Python `src/` package with `pyproject.toml` and `uv` so imports work identically in scripts, FastAPI, Docker, and `pytest`.
- What the **Model Context Protocol (MCP)** actually looks like on the wire (JSON-RPC 2.0 over `stdin`/`stdout` pipes).
- Why MCP uses `MCPServer` (renamed from `FastMCP` in `mcp` v2) to auto-generate tool schemas from Python type hints and docstrings.
- Why MCP `stdio` servers must **never** write logs to `stdout` (because `stdout` carries protocol messages; logs go to `stderr`).
- How an MCP client spawns a server subprocess, discovers its tools (`list_tools`), and invokes one (`call_tool`).

---

## 2. Key Concepts Explained Simply

### What is MCP (Model Context Protocol)?
Think of **MCP** like USB-C for AI tools. Without MCP, every agent framework writes custom glue code for Notes, Jira, Slack, SQL, etc. With MCP, any tool provider writes one **MCP Server** exposing standard capabilities, and any **MCP Client** can discover and call those tools using the exact same protocol.

MCP defines three main roles:
1. **MCP Host:** The overall application running the AI agent (in ToolMesh, our FastAPI + LangGraph backend).
2. **MCP Client:** The connector inside the host (in ToolMesh, the **Gateway's** internal MCP client—never the LLM directly) that maintains a 1:1 connection to a server.
3. **MCP Server:** A focused process that exposes **Tools** (executable functions), **Resources** (read-only data), or **Prompts** (reusable templates).

- Official MCP Overview & Docs: [modelcontextprotocol.io](https://modelcontextprotocol.io/)
- Official MCP Python SDK Docs (v2): [py.sdk.modelcontextprotocol.io](https://py.sdk.modelcontextprotocol.io/)
- Official MCP Python SDK Repository: [github.com/modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk)
- PyPI Package: [pypi.org/project/mcp](https://pypi.org/project/mcp/)

### `MCPServer` vs `FastMCP` (Important v2 Update)
If you read older tutorials online, you will see `from mcp.server.fastmcp import FastMCP`. In **`mcp` v2.x** (we installed `mcp==2.3.0`), `FastMCP` was renamed to **`MCPServer`** (`from mcp.server import MCPServer`), client connections use a unified **`Client`** class (`from mcp import Client, StdioServerParameters`), and Pydantic fields like `Tool.inputSchema` became snake_case (`Tool.input_schema`).
- Official v2 Migration Guide: [py.sdk.modelcontextprotocol.io/v2/migration/](https://py.sdk.modelcontextprotocol.io/v2/migration/)

### What is `stdio` Transport?
With **`stdio` transport**, the client launches the server as a child subprocess (e.g., `python -m toolmesh.servers.hello_server`) and sends JSON-RPC messages over the child's `stdin` and reads responses from its `stdout`.
- **No network ports** to manage or expose.
- **No URLs** to validate—making it impossible for prompt injection to trick the client into calling an external HTTP endpoint.
- **Golden rule:** Never use `print()` inside an `stdio` MCP server; `stdout` belongs strictly to JSON-RPC frames. Write any diagnostics to `sys.stderr`.

### Why `uv` and a `src/` Layout?
**`uv`** manages the Python interpreter, virtual environment (`.venv`), lockfile (`uv.lock`), and dependencies in one fast tool. Using a `src/toolmesh/` layout guarantees that `pytest` tests the installed package rather than accidentally importing files from the working directory.
- Official `uv` Docs: [docs.astral.sh/uv](https://docs.astral.sh/uv/)
- Official `pytest` Docs: [docs.pytest.org](https://docs.pytest.org/)

---

## 3. Design Decisions and Alternatives Considered

| Decision | Choice Made | Alternative(s) Considered | Why This Choice Wins for ToolMesh |
| :--- | :--- | :--- | :--- |
| **MCP SDK Version** | Official `mcp>=2.0` (`MCPServer` + `Client`) | Pinning legacy `mcp<2` (`FastMCP` + `ClientSession`) | Aligns with the current official Python SDK and avoids learning deprecated boilerplate. |
| **MCP Transport (Phase 0)** | `stdio` subprocess | Streamable HTTP / SSE on localhost | Keeps mock servers isolated without open ports or URL handling; aligns with ToolMesh's no-arbitrary-URL security rule. |
| **Package Layout** | `src/toolmesh/` with `pyproject.toml` | Flat `toolmesh/` folder at repo root | Prevents import-shadowing bugs during testing and keeps Docker packaging clean. |
| **Dependency Manager** | `uv` (`uv.lock`) | `pip` + `requirements.txt` | Reproducible lockfile, faster installs, and clean `uv run` command execution. |
| **Secrets Hygiene** | `.env.example` committed, `.env` in `.gitignore` | Relying on developer memory | Prevents accidental API key leaks from commit #1. |

---

## 4. Files Created or Changed

- `docs/phase-0.md` — This Phase 0 guide.
- `pyproject.toml` — Project metadata, Python `>=3.11` constraint, `mcp[cli]>=2.0.0`, and `pytest>=8.0.0` (dev).
- `uv.lock` — Exact locked dependency versions (`mcp==2.3.0`, `pytest==9.2.0`).
- `.gitignore` — Excludes `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, and local data/DB files.
- `.env.example` — Placeholder environment variable template (no real secrets).
- `src/toolmesh/__init__.py` — Package marker.
- `src/toolmesh/servers/__init__.py` — Servers subpackage marker.
- `src/toolmesh/servers/hello_server.py` — Minimal `MCPServer("hello-toolmesh")` exposing `ping` and `greet` over `stdio`.
- `scripts/hello_mcp_client.py` — Standalone script that spawns `hello_server.py` via `Client(StdioServerParameters(...))`, lists tools, and calls `ping` and `greet`.
- `tests/test_phase0_mcp.py` — Automated `pytest` verifying tool discovery (`input_schema`) and tool execution over real MCP `stdio`.

---

## 5. How to Run and Test It

Run these commands from the repo root (`e:\Tool_Mesh`):

1. **Install dependencies and create `.venv`:**
   ```powershell
   uv sync
   ```
2. **Run the standalone hello-world MCP client (spawns the hello MCP server automatically):**
   ```powershell
   uv run --no-sync python scripts/hello_mcp_client.py
   ```
3. **Run the Phase 0 automated tests:**
   ```powershell
   uv run --no-sync pytest tests/test_phase0_mcp.py -v
   ```
4. *(Optional)* **Inspect the server interactively in the MCP Inspector:**
   ```powershell
   uv run --no-sync mcp dev src/toolmesh/servers/hello_server.py
   ```

---

## 6. Definition of Done (Checklist)

- [x] `pyproject.toml`, `.gitignore`, and `.env.example` exist and `.env` is ignored by git.
- [x] `uv sync` succeeds cleanly without errors.
- [x] `src/toolmesh/servers/hello_server.py` runs as a valid MCP server over `stdio`.
- [x] `scripts/hello_mcp_client.py` connects over `stdio`, discovers tools, invokes them, and prints the results.
- [x] `uv run --no-sync pytest tests/test_phase0_mcp.py -v` passes (2/2 tests).
- [x] `docs/phase-0.md` is updated with final file details and committed with a clear message.

---

## 7. Known Limitations and Next Steps

### Known Limitations in Phase 0
- Only a single toy `hello_server.py` exists; there is no database, no semantic search, no policy gateway, and no LLM agent yet.
- Each `Client(...)` context spawns a short-lived subprocess; connection pooling/reuse optimization is deferred until the gateway phase if needed.

### Next Steps (Phase 1)
- Design and initialize the SQLite control-plane schema (`servers`, `tools` with `risk_level`, `policies`, `runs`, `audit_log`).
- Build the three mock MCP servers (**Notes**, **Issue Tracker**, and **Read-Only SQL**) backed by isolated mock data.
- Stand up the initial FastAPI app with a `/health` endpoint.
