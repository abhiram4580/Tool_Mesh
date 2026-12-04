from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from toolmesh.api.routes import router
from toolmesh.config import get_settings
from toolmesh.db.database import async_init_database, get_connection
from toolmesh.logging_config import get_logger, setup_logging
from toolmesh.registry.repository import list_tools
from toolmesh.registry.vector_store import (
    FastEmbedder,
    ToolVectorStore,
    create_qdrant_client,
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_dir, settings.log_level)
    logger.info("Starting ToolMesh API and initializing registry database")
    await async_init_database(settings)

    qdrant_client = create_qdrant_client(settings)
    embedder = FastEmbedder(model_name=settings.embedding_model)
    vector_store = ToolVectorStore(
        client=qdrant_client,
        collection_name=settings.qdrant_collection,
        embedder=embedder,
    )

    conn = get_connection(settings.db_path)
    try:
        vector_store.sync_tools(list_tools(conn))
    finally:
        conn.close()

    app.state.settings = settings
    app.state.vector_store = vector_store
    logger.info("ToolMesh API startup complete")
    try:
        yield
    finally:
        # Release Qdrant's local portalocker file handle cleanly on shutdown.
        qdrant_client.close()
        logger.info("ToolMesh API shutting down")


app = FastAPI(
    title="ToolMesh",
    description="On-demand MCP tool discovery behind a policy gateway.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(router)
