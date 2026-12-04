from collections.abc import Iterator
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from toolmesh.db.database import get_connection
from toolmesh.logging_config import get_logger
from toolmesh.registry.models import RiskLevel, ServerRecord, ToolRecord, ToolSearchHit
from toolmesh.registry.repository import list_servers, list_tools
from toolmesh.registry.vector_store import ToolVectorStore

logger = get_logger(__name__)
router = APIRouter()


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_vector_store(request: Request) -> ToolVectorStore:
    return request.app.state.vector_store


@router.get("/health")
def health(conn: sqlite3.Connection = Depends(get_db)) -> dict[str, str | int]:
    try:
        conn.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        logger.exception("Health check database query failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from exc

    return {
        "status": "ok",
        "servers": len(list_servers(conn)),
        "tools": len(list_tools(conn)),
    }


@router.get("/registry/servers", response_model=list[ServerRecord])
def get_servers(conn: sqlite3.Connection = Depends(get_db)) -> list[ServerRecord]:
    return list_servers(conn)


@router.get("/registry/tools", response_model=list[ToolRecord])
def get_tools(
    server_id: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[ToolRecord]:
    return list_tools(conn, server_id=server_id)


@router.get("/registry/search", response_model=list[ToolSearchHit])
def search_registry(
    q: str = Query(..., min_length=1, description="Natural-language tool search query."),
    k: int = Query(default=5, ge=1, le=20, description="Maximum number of tools to return."),
    server_id: str | None = None,
    risk_level: RiskLevel | None = None,
    conn: sqlite3.Connection = Depends(get_db),
    vector_store: ToolVectorStore = Depends(get_vector_store),
) -> list[ToolSearchHit]:
    hits = vector_store.search(conn, q, k=k, server_id=server_id, risk_level=risk_level)
    logger.debug("Registry search q=%r k=%d returned %d hits", q, k, len(hits))
    return hits
