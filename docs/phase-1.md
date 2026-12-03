# Phase 1: Mock MCP Servers, SQL Registry, and Hello-World FastAPI

> **Status:** Completed (15 tools across 3 mock MCP servers, SQL registry, and FastAPI `/health` verified).

## 1. Goal and What I Will Learn

### Goal
Build ToolMesh's data foundation:
1. A SQLite **control-plane database** (`data/toolmesh.db`) with 5 tables: `servers`, `tools` (tagged with `risk_level`), `policies`, `runs`, and `audit_log`.
2. Three **mock MCP servers** (`notes`, `issues`, `sql`) exposing **15 tools** over MCP `stdio` (8 `read`, 5 `write`, 2 `destructive`), backed by isolated mock data.
3. A **hello-world FastAPI app** with `GET /health` and read-only registry inspection (`GET /registry/servers`, `GET /registry/tools`) to verify the database and app startup cleanly.

### What I Will Learn
- How to separate a **control-plane database** (`toolmesh.db`: registry, policies, runs, audit logs) from **data-plane mock data** (`mock_data.db` / `sample.db`), and why mixing them would be dangerous.
- How to lock down a read-only SQLite tool at **multiple layers** (query validation + SQLite URI `?mode=ro` + `PRAGMA query_only = ON`).
- How to tag tools with `risk_level` (`read`, `write`, `destructive`) so policies in Phase 3 can govern entire categories of tools consistently.
- How FastAPI's `lifespan` context manager initializes databases on startup and works cleanly with `TestClient`.

---

## 2. Key Concepts Explained Simply

### Control Plane vs. Data Plane (Two Separate Databases)
Think of ToolMesh as having two completely separate worlds:
- **Control Plane (`data/toolmesh.db`):** ToolMesh's own brain—registered MCP `servers`, `tools` + `risk_level`, `policies`, agent `runs`, and the `audit_log`. Tools executed by the agent should **never** have access to this file.
- **Data Plane (`data/sample.db` + `data/mock_state.json`):** Fake business data that the mock MCP servers read and mutate (notes, bug issues, and a sample orders/customers SQLite database). Separating them also means our Phase 5 eval suite can reset mock data before each scripted task without wiping `runs` or `audit_log`.

### Why Tag Every Tool with a `risk_level`?
As tool catalogs grow, writing a custom rule for every single tool becomes fragile. Tagging each tool with one of three levels gives policies sensible defaults:
- `read`: Safe queries with no side effects (`list_notes`, `get_issue`, `run_select_query`).
- `write`: Creates or updates mock state (`create_note`, `add_comment`, `close_issue`).
- `destructive`: Permanently removes data (`delete_note`, `delete_issue`).

### Defense-in-Depth for Read-Only SQL
Never rely on a single `if query.startswith("SELECT")` check—attackers can bypass naive string checks with whitespace, comments (`/* ... */`), or multi-statement queries (`SELECT 1; DROP TABLE ...`).
Our read-only SQL server will enforce **three layers**:
1. Strip comments/whitespace, reject `;` multi-statements, and allow only `SELECT` / `WITH ... SELECT`.
2. Open SQLite with a read-only URI (`uri=True` + `?mode=ro`), so the SQLite engine itself rejects writes at the OS/driver level.
3. Execute `PRAGMA query_only = ON` on the connection as an extra safeguard.

### FastAPI `lifespan` & `TestClient`
FastAPI uses an `@asynccontextmanager` `lifespan(app)` function to run setup code (initializing SQLite tables and seeding default servers/tools/policies) when the server starts, and cleanup when it stops. During tests, wrapping `TestClient(app)` in a `with TestClient(app) as client:` block ensures that `lifespan` actually runs.

### Official Documentation Links
- FastAPI Documentation: [fastapi.tiangolo.com](https://fastapi.tiangolo.com/)
- FastAPI Lifespan Events: [fastapi.tiangolo.com/advanced/events/](https://fastapi.tiangolo.com/advanced/events/)
- FastAPI Testing (`TestClient`): [fastapi.tiangolo.com/tutorial/testing/](https://fastapi.tiangolo.com/tutorial/testing/)
- Python `sqlite3` Docs (URI connections & `?mode=ro`): [docs.python.org/3/library/sqlite3.html](https://docs.python.org/3/library/sqlite3.html)
- Pydantic v2 Docs: [docs.pydantic.dev/latest/](https://docs.pydantic.dev/latest/)
- MCP Python SDK Docs (v2): [py.sdk.modelcontextprotocol.io](https://py.sdk.modelcontextprotocol.io/)

---

## 3. Design Decisions and Alternatives Considered

| Decision | Choice Made | Alternative(s) Considered | Why This Choice Fits ToolMesh |
| :--- | :--- | :--- | :--- |
| **SQL Library** | Built-in Python `sqlite3` + raw `schema.sql` + Pydantic models | Full SQLAlchemy ORM + Alembic | Keeps SQL explicit, small, and easy to read for a 5-table learning project while keeping migrations transparent. |
| **Control vs. Mock DB** | Separate `toolmesh.db` and `sample.db` / mock store | One shared SQLite file | Prevents the read-only SQL server from reading `policies`/`audit_log`, and makes eval resets trivial in Phase 5. |
| **Mock State Persistence** | File-backed JSON (`mock_state.json`) for Notes/Issues + SQLite for `sample.db` | Pure in-memory Python dicts | Because `stdio` MCP servers run as subprocesses, state written by one call must persist on disk across separate calls. |
| **Tool Sync to Registry** | Seed script reads tool schemas directly from `MCPServer.list_tools()` into SQLite | Manually duplicating schemas in SQL | Keeps tool descriptions and JSON schemas in sync with the actual `@mcp.tool()` definitions. Note: in `mcp==2.3.0`, tools returning `list` expose their structured payload under `structured_content["result"]`. |
| **Server Addressing** | Fixed `module_path` (e.g., `toolmesh.servers.notes_server`) | Storing HTTP URLs in DB | Guarantees the app never accepts or calls arbitrary URLs. |

---

## 4. Files Created or Changed

- `docs/phase-1.md` — This Phase 1 guide.
- `pyproject.toml` & `uv.lock` — Added `fastapi`, `httpx`, `pydantic`, `python-dotenv`, and `uvicorn[standard]`.
- `src/toolmesh/config.py` — Typed paths/settings loaded from environment variables with local `data/` defaults.
- `src/toolmesh/db/__init__.py` — Database package marker.
- `src/toolmesh/db/schema.sql` — SQLite DDL for `servers`, `tools`, `policies`, `runs`, `audit_log`.
- `src/toolmesh/db/database.py` — Connection helper, schema initialization, server/tool `risk_level` catalog, and idempotent seeding (including default policies).
- `src/toolmesh/servers/mock_store.py` — Atomic JSON store + reset/seed helpers for starter Notes and Issues.
- `src/toolmesh/servers/sample_db.py` — Creates and resets `data/sample.db` (`customers`, `products`, `orders`).
- `src/toolmesh/servers/notes_server.py` — MCP `stdio` server (`create_note`, `get_note`, `search_notes`, `list_notes`, `delete_note`).
- `src/toolmesh/servers/issues_server.py` — MCP `stdio` server (`create_issue`, `list_issues`, `get_issue`, `update_issue_status`, `add_comment`, `close_issue`, `delete_issue`).
- `src/toolmesh/servers/sql_server.py` — MCP `stdio` server (`list_tables`, `describe_table`, `run_select_query`) with comment/keyword validation + `?mode=ro` + `PRAGMA query_only = ON`.
- `src/toolmesh/registry/__init__.py` — Registry package marker.
- `src/toolmesh/registry/models.py` — Pydantic models (`RiskLevel`, `PolicyEffect`, `ServerRecord`, `ToolRecord`, `PolicyRecord`).
- `src/toolmesh/registry/repository.py` — SQL helpers to upsert and query servers, tools, and policies.
- `src/toolmesh/api/__init__.py` — API package marker.
- `src/toolmesh/api/main.py` — FastAPI app with `lifespan`, `GET /health`, `GET /registry/servers`, and `GET /registry/tools`.
- `tests/test_registry_db.py` — Tests covering SQL schema + seeding, all 3 mock MCP servers over `stdio`, SQL read-only blocking, and FastAPI endpoints.

---

## 5. How to Run and Test It

Run from `e:\Tool_Mesh`:

1. **Install updated dependencies:**
   ```powershell
   uv sync
   ```
2. **Run the FastAPI server locally (auto-initializes and seeds SQLite on startup):**
   ```powershell
   uv run --no-sync uvicorn toolmesh.api.main:app --reload
   ```
3. **Check the endpoints in a browser or second terminal:**
   - `GET http://127.0.0.1:8000/health`
   - `GET http://127.0.0.1:8000/registry/servers`
   - `GET http://127.0.0.1:8000/registry/tools`
4. **Run the Phase 0 + Phase 1 test suite:**
   ```powershell
   uv run --no-sync pytest -v
   ```

---

## 6. Definition of Done (Checklist)

- [x] `schema.sql` creates all 5 tables (`servers`, `tools`, `policies`, `runs`, `audit_log`) with `risk_level` constraints.
- [x] All 3 mock MCP servers (`notes`, `issues`, `sql`) run over `stdio` and persist mock state cleanly across calls.
- [x] `sql_server.py` blocks `INSERT`/`UPDATE`/`DELETE`/`DROP`/`PRAGMA` writes and multi-statement queries at both validation and SQLite `?mode=ro` levels.
- [x] Registry seeding populates 3 servers, 15 tools, and 4 default policies idempotently.
- [x] FastAPI starts cleanly and `GET /health` returns HTTP `200` with SQLite connectivity verified.
- [x] `uv run --no-sync pytest -v` passes all 7 tests across Phase 0 and Phase 1.
- [x] `docs/phase-1.md` is updated and Phase 1 is committed with a clear message.

---

## 7. Known Limitations and Next Steps

### Known Limitations in Phase 1
- Tool lookup in SQL only supports exact listing—there is no semantic vector search yet.
- Policies are stored in SQLite, but no Gateway enforces them yet (`POST /gateway/call` comes in Phase 3).
- No LLM agent or UI exists yet.

### Next Steps (Phase 2)
- Embed tool descriptions into **Qdrant** and add `GET /registry/search`.
- Write 40 evaluation queries and measure `recall@k`.
