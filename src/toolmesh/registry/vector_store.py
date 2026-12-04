import sqlite3
from typing import Protocol
import uuid

from fastembed import TextEmbedding
from qdrant_client import QdrantClient, models

from toolmesh.config import Settings
from toolmesh.logging_config import get_logger
from toolmesh.registry.models import RiskLevel, ToolRecord, ToolSearchHit
from toolmesh.registry.repository import get_tool

logger = get_logger(__name__)


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    """Thin wrapper around FastEmbed's local ONNX text embedding model."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [vec.tolist() for vec in self._model.embed(texts)]


def build_tool_document(tool: ToolRecord) -> str:
    """Format a tool's metadata and parameter names into searchable text."""
    props = tool.input_schema.get("properties", {})
    param_names = ", ".join(props.keys())
    if param_names:
        return f"{tool.server_id} {tool.name}: {tool.description} Parameters: {param_names}."
    return f"{tool.server_id} {tool.name}: {tool.description}"


def tool_point_id(tool_id: str) -> str:
    """Derive a stable UUID from tool_id so upserts never create duplicate points."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, tool_id))


def create_qdrant_client(settings: Settings) -> QdrantClient:
    """Connect to remote Qdrant if QDRANT_URL is set, otherwise use local disk storage."""
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url)
    qdrant_dir = settings.qdrant_path or (settings.data_dir / "qdrant")
    qdrant_dir.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(qdrant_dir))


class ToolVectorStore:
    def __init__(
        self,
        client: QdrantClient,
        collection_name: str = "toolmesh_tools",
        embedder: Embedder | None = None,
    ) -> None:
        self.client = client
        self.collection_name = collection_name
        self.embedder = embedder or FastEmbedder()

    def ensure_collection(self, vector_size: int) -> None:
        if self.client.collection_exists(self.collection_name):
            return
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE,
            ),
        )

    def sync_tools(self, tools: list[ToolRecord]) -> int:
        """Embed enabled tools and upsert them into Qdrant."""
        enabled_tools = [tool for tool in tools if tool.enabled]
        if not enabled_tools:
            return 0

        documents = [build_tool_document(tool) for tool in enabled_tools]
        vectors = self.embedder.embed(documents)
        self.ensure_collection(len(vectors[0]))

        points = [
            models.PointStruct(
                id=tool_point_id(tool.id),
                vector=vector,
                payload={
                    "tool_id": tool.id,
                    "server_id": tool.server_id,
                    "risk_level": tool.risk_level,
                },
            )
            for tool, vector in zip(enabled_tools, vectors)
        ]
        self.client.upsert(collection_name=self.collection_name, points=points)
        logger.info("Synced %d tools to Qdrant collection '%s'", len(points), self.collection_name)
        return len(points)

    def search(
        self,
        conn: sqlite3.Connection,
        query: str,
        *,
        k: int = 5,
        server_id: str | None = None,
        risk_level: RiskLevel | None = None,
    ) -> list[ToolSearchHit]:
        """Semantic search for tools, returning authoritative records from SQLite."""
        cleaned = query.strip()
        if not cleaned or not self.client.collection_exists(self.collection_name):
            return []

        query_vector = self.embedder.embed([cleaned])[0]
        query_filter = _build_filter(server_id=server_id, risk_level=risk_level)

        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=k,
            with_payload=True,
        )

        hits: list[ToolSearchHit] = []
        for point in response.points:
            payload = point.payload or {}
            tool_id = payload.get("tool_id")
            if not isinstance(tool_id, str):
                continue

            # Join back to SQLite so disabled tools or stale schemas are never returned.
            tool = get_tool(conn, tool_id)
            if tool is None or not tool.enabled:
                continue
            hits.append(ToolSearchHit(score=round(float(point.score), 4), tool=tool))
        return hits


def _build_filter(
    *,
    server_id: str | None,
    risk_level: RiskLevel | None,
) -> models.Filter | None:
    conditions: list[models.FieldCondition] = []
    if server_id is not None:
        conditions.append(
            models.FieldCondition(key="server_id", match=models.MatchValue(value=server_id))
        )
    if risk_level is not None:
        conditions.append(
            models.FieldCondition(key="risk_level", match=models.MatchValue(value=risk_level))
        )
    return models.Filter(must=conditions) if conditions else None
