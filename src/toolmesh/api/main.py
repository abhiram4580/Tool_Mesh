from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, Request

from toolmesh.config import get_settings
from toolmesh.db.database import async_init_database, get_connection
from toolmesh.logging_config import get_logger, setup_logging
from toolmesh.registry.models import ServerRecord, ToolRecord
from toolmesh.registry.repository import list_servers, list_tools

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_dir, settings.log_level)
    logger.info("Starting ToolMesh API and initializing registry database")
    await async_init_database(settings)
    app.state.settings = settings
    logger.info("ToolMesh API startup complete")
    yield
    logger.info("ToolMesh API shutting down")


app = FastAPI(
    title="ToolMesh",
    description="On-demand MCP tool discovery behind a policy gateway.",
    version="0.1.0",
    lifespan=lifespan,
)


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


@app.get("/health")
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


@app.get("/registry/servers", response_model=list[ServerRecord])
def get_servers(conn: sqlite3.Connection = Depends(get_db)) -> list[ServerRecord]:
    return list_servers(conn)


@app.get("/registry/tools", response_model=list[ToolRecord])
def get_tools(
    server_id: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[ToolRecord]:
    return list_tools(conn, server_id=server_id)
