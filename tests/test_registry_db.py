import asyncio
import json
import os
from pathlib import Path
import sqlite3
import sys

from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters
import pytest

from toolmesh.api.main import app
from toolmesh.config import Settings
from toolmesh.db.database import get_connection, init_database
from toolmesh.registry.repository import list_policies, list_servers, list_tools


def _test_settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "toolmesh.db",
        sample_db_path=tmp_path / "sample.db",
        mock_state_path=tmp_path / "mock_state.json",
        log_dir=tmp_path / "logs",
        log_level="INFO",
    )


def _stdio_params(module_path: str, data_dir: Path) -> StdioServerParameters:
    env = dict(os.environ)
    env["TOOLMESH_DATA_DIR"] = str(data_dir)
    env["TOOLMESH_LOG_DIR"] = str(data_dir / "logs")
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", module_path],
        env=env,
    )


def _unwrap_result(result) -> object:
    if result.structured_content is not None:
        data = result.structured_content
        # MCPServer wraps non-dict return types (e.g., list) in {"result": ...}.
        return data["result"] if list(data.keys()) == ["result"] else data
    text = "\n".join(b.text for b in result.content if hasattr(b, "text"))
    return json.loads(text)


def test_schema_and_seeding_idempotent(tmp_path: Path) -> None:
    cfg = _test_settings(tmp_path)
    init_database(cfg)
    init_database(cfg)

    conn = get_connection(cfg.db_path)
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert {"servers", "tools", "policies", "runs", "audit_log"}.issubset(tables)

        servers = list_servers(conn)
        tools = list_tools(conn)
        policies = list_policies(conn)

        assert [s.id for s in servers] == ["issues", "notes", "sql"]
        assert len(tools) == 15
        assert len(policies) == 4

        risk_counts = {level: 0 for level in ("read", "write", "destructive")}
        for tool in tools:
            risk_counts[tool.risk_level] += 1
        assert risk_counts == {"read": 8, "write": 5, "destructive": 2}

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO tools (id, server_id, name, description, input_schema_json, risk_level)
                VALUES ('bad.tool', 'notes', 'bad', 'bad', '{}', 'admin')
                """
            )
    finally:
        conn.close()


def test_notes_mcp_server_stdio(tmp_path: Path) -> None:
    async def run() -> None:
        params = _stdio_params("toolmesh.servers.notes_server", tmp_path)
        async with Client(params) as client:
            created = _unwrap_result(
                await client.call_tool(
                    "create_note",
                    {"title": "Sprint Retro", "body": "Keep policy tests strict.", "tags": ["retro"]},
                )
            )
            note_id = created["id"]
            assert created["title"] == "Sprint Retro"

            fetched = _unwrap_result(await client.call_tool("get_note", {"note_id": note_id}))
            assert fetched["body"] == "Keep policy tests strict."

            found = _unwrap_result(await client.call_tool("search_notes", {"query": "strict"}))
            assert any(n["id"] == note_id for n in found)

            listed = _unwrap_result(await client.call_tool("list_notes", {"tag": "retro"}))
            assert [n["id"] for n in listed] == [note_id]

            deleted = _unwrap_result(await client.call_tool("delete_note", {"note_id": note_id}))
            assert deleted == {"deleted": note_id}

            missing = await client.call_tool("get_note", {"note_id": note_id})
            assert missing.is_error

    asyncio.run(run())


def test_issues_mcp_server_stdio(tmp_path: Path) -> None:
    async def run() -> None:
        params = _stdio_params("toolmesh.servers.issues_server", tmp_path)
        async with Client(params) as client:
            created = _unwrap_result(
                await client.call_tool(
                    "create_issue",
                    {"title": "Cache miss bug", "description": "Stale cache on update.", "priority": "high"},
                )
            )
            issue_id = created["id"]
            assert created["status"] == "open"

            updated = _unwrap_result(
                await client.call_tool(
                    "update_issue_status",
                    {"issue_id": issue_id, "status": "in_progress"},
                )
            )
            assert updated["status"] == "in_progress"

            commented = _unwrap_result(
                await client.call_tool(
                    "add_comment",
                    {"issue_id": issue_id, "author": "qa", "body": "Reproduced locally."},
                )
            )
            assert len(commented["comments"]) == 1

            closed = _unwrap_result(
                await client.call_tool(
                    "close_issue",
                    {"issue_id": issue_id, "resolution": "fixed"},
                )
            )
            assert closed["status"] == "closed"
            assert closed["resolution"] == "fixed"

            high_issues = _unwrap_result(
                await client.call_tool("list_issues", {"priority": "high"})
            )
            assert any(i["id"] == issue_id for i in high_issues)

            bad_status = await client.call_tool(
                "update_issue_status",
                {"issue_id": issue_id, "status": "unknown"},
            )
            assert bad_status.is_error

            deleted = _unwrap_result(await client.call_tool("delete_issue", {"issue_id": issue_id}))
            assert deleted == {"deleted": issue_id}

    asyncio.run(run())


def test_sql_mcp_server_stdio_readonly(tmp_path: Path) -> None:
    async def run() -> None:
        params = _stdio_params("toolmesh.servers.sql_server", tmp_path)
        async with Client(params) as client:
            tables = _unwrap_result(await client.call_tool("list_tables"))
            assert tables == ["customers", "orders", "products"]

            cols = _unwrap_result(await client.call_tool("describe_table", {"table_name": "orders"}))
            assert any(c["name"] == "total_usd" for c in cols)

            query_res = _unwrap_result(
                await client.call_tool(
                    "run_select_query",
                    {
                        "query": (
                            "SELECT c.name, SUM(o.total_usd) AS spent "
                            "FROM customers c JOIN orders o ON c.id = o.customer_id "
                            "WHERE c.name != 'delete' GROUP BY c.id ORDER BY spent DESC"
                        )
                    },
                )
            )
            assert query_res["rows"][0]["name"] == "Acme Corp"
            assert query_res["rows"][0]["spent"] == 1197.0

            for bad_sql in (
                "DELETE FROM orders",
                "SELECT * FROM orders; DROP TABLE orders",
                "PRAGMA table_info(orders)",
                "INSERT INTO customers VALUES (99, 'X', 'x@x', 'pro', 'US')",
                "/* sneaky */ UPDATE customers SET plan = 'free'",
            ):
                blocked = await client.call_tool("run_select_query", {"query": bad_sql})
                assert blocked.is_error, f"Expected write/unsafe SQL to fail: {bad_sql}"

    asyncio.run(run())


def test_fastapi_health_and_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOLMESH_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TOOLMESH_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.delenv("TOOLMESH_DB_PATH", raising=False)
    monkeypatch.delenv("TOOLMESH_SAMPLE_DB_PATH", raising=False)
    monkeypatch.delenv("TOOLMESH_MOCK_STATE_PATH", raising=False)

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "servers": 3, "tools": 15}

        servers = client.get("/registry/servers")
        assert servers.status_code == 200
        assert [s["id"] for s in servers.json()] == ["issues", "notes", "sql"]

        sql_tools = client.get("/registry/tools", params={"server_id": "sql"})
        assert sql_tools.status_code == 200
        assert [t["name"] for t in sql_tools.json()] == [
            "describe_table",
            "list_tables",
            "run_select_query",
        ]
