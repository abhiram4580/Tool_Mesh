import json
import sqlite3

from toolmesh.registry.models import PolicyRecord, RiskLevel, ServerRecord, ToolRecord


def _row_to_server(row: sqlite3.Row) -> ServerRecord:
    return ServerRecord(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        transport=row["transport"],
        module_path=row["module_path"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
    )


def _row_to_tool(row: sqlite3.Row) -> ToolRecord:
    return ToolRecord(
        id=row["id"],
        server_id=row["server_id"],
        name=row["name"],
        description=row["description"],
        input_schema=json.loads(row["input_schema_json"]),
        risk_level=row["risk_level"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
    )


def _row_to_policy(row: sqlite3.Row) -> PolicyRecord:
    return PolicyRecord(
        id=row["id"],
        target_type=row["target_type"],
        target_value=row["target_value"],
        effect=row["effect"],
        rate_limit_per_min=row["rate_limit_per_min"],
        description=row["description"],
        created_at=row["created_at"],
    )


def upsert_server(
    conn: sqlite3.Connection,
    *,
    server_id: str,
    name: str,
    description: str,
    transport: str,
    module_path: str,
) -> None:
    conn.execute(
        """
        INSERT INTO servers (id, name, description, transport, module_path)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            description = excluded.description,
            transport = excluded.transport,
            module_path = excluded.module_path
        """,
        (server_id, name, description, transport, module_path),
    )


def upsert_tool(
    conn: sqlite3.Connection,
    *,
    tool_id: str,
    server_id: str,
    name: str,
    description: str,
    input_schema: dict,
    risk_level: RiskLevel,
) -> None:
    conn.execute(
        """
        INSERT INTO tools (id, server_id, name, description, input_schema_json, risk_level)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            server_id = excluded.server_id,
            name = excluded.name,
            description = excluded.description,
            input_schema_json = excluded.input_schema_json,
            risk_level = excluded.risk_level
        """,
        (tool_id, server_id, name, description, json.dumps(input_schema), risk_level),
    )


def insert_policy_if_missing(
    conn: sqlite3.Connection,
    *,
    target_type: str,
    target_value: str,
    effect: str,
    rate_limit_per_min: int | None,
    description: str,
) -> None:
    # Keep existing user/test policy overrides intact on restart.
    conn.execute(
        """
        INSERT OR IGNORE INTO policies (
            target_type, target_value, effect, rate_limit_per_min, description
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (target_type, target_value, effect, rate_limit_per_min, description),
    )


def list_servers(conn: sqlite3.Connection) -> list[ServerRecord]:
    rows = conn.execute("SELECT * FROM servers ORDER BY id").fetchall()
    return [_row_to_server(row) for row in rows]


def list_tools(conn: sqlite3.Connection, server_id: str | None = None) -> list[ToolRecord]:
    if server_id is None:
        rows = conn.execute("SELECT * FROM tools ORDER BY id").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tools WHERE server_id = ? ORDER BY id",
            (server_id,),
        ).fetchall()
    return [_row_to_tool(row) for row in rows]


def get_tool(conn: sqlite3.Connection, tool_id: str) -> ToolRecord | None:
    row = conn.execute("SELECT * FROM tools WHERE id = ?", (tool_id,)).fetchone()
    return _row_to_tool(row) if row is not None else None


def list_policies(conn: sqlite3.Connection) -> list[PolicyRecord]:
    rows = conn.execute("SELECT * FROM policies ORDER BY id").fetchall()
    return [_row_to_policy(row) for row in rows]
