import asyncio
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from mcp.server import MCPServer

from toolmesh.config import Settings, get_settings
from toolmesh.logging_config import get_logger
from toolmesh.registry.models import RiskLevel
from toolmesh.registry.repository import (
    insert_policy_if_missing,
    upsert_server,
    upsert_tool,
)
from toolmesh.servers import issues_server, notes_server, sql_server
from toolmesh.servers.mock_store import load_state
from toolmesh.servers.sample_db import ensure_sample_db

logger = get_logger(__name__)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@dataclass(frozen=True)
class ServerSpec:
    id: str
    name: str
    description: str
    module_path: str
    mcp: MCPServer
    risk_levels: dict[str, RiskLevel]


SERVER_SPECS: tuple[ServerSpec, ...] = (
    ServerSpec(
        id="notes",
        name="Notes Server",
        description="Create, read, search, list, and delete mock workspace notes.",
        module_path="toolmesh.servers.notes_server",
        mcp=notes_server.mcp,
        risk_levels={
            "create_note": "write",
            "get_note": "read",
            "search_notes": "read",
            "list_notes": "read",
            "delete_note": "destructive",
        },
    ),
    ServerSpec(
        id="issues",
        name="Issue Tracker Server",
        description="Manage mock bug tickets, statuses, comments, and closures.",
        module_path="toolmesh.servers.issues_server",
        mcp=issues_server.mcp,
        risk_levels={
            "create_issue": "write",
            "list_issues": "read",
            "get_issue": "read",
            "update_issue_status": "write",
            "add_comment": "write",
            "close_issue": "write",
            "delete_issue": "destructive",
        },
    ),
    ServerSpec(
        id="sql",
        name="Read-Only SQL Server",
        description="Inspect tables and run read-only SELECT queries against sample data.",
        module_path="toolmesh.servers.sql_server",
        mcp=sql_server.mcp,
        risk_levels={
            "list_tables": "read",
            "describe_table": "read",
            "run_select_query": "read",
        },
    ),
)

DEFAULT_POLICIES: tuple[tuple[str, str, str, int | None, str], ...] = (
    ("risk_level", "read", "allow", 60, "Allow read-only tools up to 60 calls/min."),
    ("risk_level", "write", "allow", 30, "Allow write tools up to 30 calls/min."),
    ("risk_level", "destructive", "needs_approval", 10, "Require human approval for destructive tools."),
    ("tool", "issues.delete_issue", "deny", None, "Block permanent issue deletion; close issues instead."),
)


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or get_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


async def async_init_database(settings: Settings | None = None) -> None:
    """Create SQLite tables, initialize mock data, and sync MCP server tools."""
    cfg = settings or get_settings()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)

    ensure_sample_db(cfg.sample_db_path)
    load_state(cfg.mock_state_path)

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(cfg.db_path)
    tool_count = 0
    try:
        conn.executescript(schema_sql)

        for spec in SERVER_SPECS:
            upsert_server(
                conn,
                server_id=spec.id,
                name=spec.name,
                description=spec.description,
                transport="stdio",
                module_path=spec.module_path,
            )
            tools = await spec.mcp.list_tools()
            for tool in tools:
                if tool.name not in spec.risk_levels:
                    logger.error("Tool %s.%s is missing a risk_level mapping", spec.id, tool.name)
                    raise KeyError(f"Missing risk_level for {spec.id}.{tool.name}")
                upsert_tool(
                    conn,
                    tool_id=f"{spec.id}.{tool.name}",
                    server_id=spec.id,
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=tool.input_schema,
                    risk_level=spec.risk_levels[tool.name],
                )
                tool_count += 1

        for target_type, target_value, effect, limit, desc in DEFAULT_POLICIES:
            insert_policy_if_missing(
                conn,
                target_type=target_type,
                target_value=target_value,
                effect=effect,
                rate_limit_per_min=limit,
                description=desc,
            )

        conn.commit()
        logger.info(
            "Database initialized: %d servers, %d tools, %d default policies",
            len(SERVER_SPECS),
            tool_count,
            len(DEFAULT_POLICIES),
        )
    finally:
        conn.close()


def init_database(settings: Settings | None = None) -> None:
    """Sync helper for scripts and tests."""
    asyncio.run(async_init_database(settings))
