import re
import sqlite3
from typing import Any

from mcp.server import MCPServer

from toolmesh.config import get_settings
from toolmesh.logging_config import get_logger, setup_logging
from toolmesh.servers.sample_db import ensure_sample_db

# Explicit name ensures `python -m ...` (__main__) still logs under the 'toolmesh' hierarchy.
logger = get_logger("toolmesh.servers.sql_server")
mcp = MCPServer("sql")

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


def _connect_readonly() -> sqlite3.Connection:
    db_path = get_settings().sample_db_path
    ensure_sample_db(db_path)

    # Opening via URI with ?mode=ro makes SQLite reject any write at the driver level.
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    return conn


def validate_select_sql(query: str) -> str:
    """Validate that a query is a single read-only SELECT or WITH statement."""
    # Strip SQL comments first so hidden keywords or leading comments cannot fool checks.
    no_block_comments = re.sub(r"/\*.*?\*/", " ", query, flags=re.DOTALL)
    no_comments = re.sub(r"--[^\n]*", " ", no_block_comments)
    cleaned = no_comments.strip()

    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()

    if not cleaned:
        logger.warning("Blocked empty SQL query")
        raise ValueError("Query must not be empty.")
    if ";" in cleaned:
        logger.warning("Blocked multi-statement SQL query")
        raise ValueError("Multiple SQL statements are not allowed.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        logger.warning("Blocked non-SELECT SQL query")
        raise ValueError("Only SELECT queries are allowed.")

    # Mask quoted string literals so values like 'delete me' don't trigger keyword blocking.
    unquoted = re.sub(r"'([^']|'')*'|\"([^\"]|\"\")*\"", " ", cleaned)
    match = FORBIDDEN_KEYWORDS.search(unquoted)
    if match:
        logger.warning("Blocked forbidden SQL keyword '%s' in read-only query", match.group(1))
        raise ValueError(f"Forbidden SQL keyword '{match.group(1)}' in read-only query.")

    return cleaned


@mcp.tool()
def list_tables() -> list[str]:
    """List all table names in the read-only sample database."""
    conn = _connect_readonly()
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [row["name"] for row in rows]
    finally:
        conn.close()


@mcp.tool()
def describe_table(table_name: str) -> list[dict[str, Any]]:
    """Return column names, types, and primary-key info for a sample database table."""
    conn = _connect_readonly()
    try:
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        ).fetchone()
        if exists is None:
            raise ValueError(f"Table '{table_name}' does not exist.")

        # Safe to format table_name now that sqlite_master confirmed it is a real table.
        rows = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
        return [
            {
                "name": row["name"],
                "type": row["type"],
                "not_null": bool(row["notnull"]),
                "primary_key": bool(row["pk"]),
            }
            for row in rows
        ]
    finally:
        conn.close()


@mcp.tool()
def run_select_query(query: str, max_rows: int = 50) -> dict[str, Any]:
    """Execute a read-only SELECT query against the sample database."""
    cleaned_sql = validate_select_sql(query)
    limit = max(1, min(max_rows, 100))

    conn = _connect_readonly()
    try:
        cursor = conn.execute(cleaned_sql)
        columns = [col[0] for col in (cursor.description or [])]
        rows = cursor.fetchmany(limit)
        logger.debug("Executed read-only SELECT returning %d rows", len(rows))
        return {
            "columns": columns,
            "rows": [dict(row) for row in rows],
            "row_count": len(rows),
        }
    finally:
        conn.close()


if __name__ == "__main__":
    setup_logging()
    mcp.run(transport="stdio")
