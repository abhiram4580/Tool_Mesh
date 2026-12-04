from pathlib import Path

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
import pytest

from evals.eval_retrieval import evaluate_retrieval, load_queries, recall_at_k
from toolmesh.api.main import app
from toolmesh.config import Settings
from toolmesh.db.database import get_connection, init_database
from toolmesh.registry.repository import list_tools
from toolmesh.registry.vector_store import FastEmbedder, ToolVectorStore


class KeywordFakeEmbedder:
    """Tiny deterministic embedder for fast unit tests without loading ONNX."""

    KEYWORDS = ("note", "issue", "sql", "select", "delete", "table", "comment", "search")

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            vec = [1.0 if kw in lower else 0.0 for kw in self.KEYWORDS]
            # Ensure non-zero vector so cosine similarity never divides by zero.
            vec.append(0.1)
            vectors.append(vec)
        return vectors


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "toolmesh.db",
        sample_db_path=tmp_path / "sample.db",
        mock_state_path=tmp_path / "mock_state.json",
        log_dir=tmp_path / "logs",
        log_level="WARNING",
        qdrant_path=tmp_path / "qdrant",
    )


def test_recall_at_k_helper() -> None:
    retrieved = ["a", "b", "c", "d", "e"]
    assert recall_at_k(retrieved, ["a", "c"], k=3) == 1.0
    assert recall_at_k(retrieved, ["a", "z"], k=3) == 0.5
    assert recall_at_k(retrieved, ["e"], k=3) == 0.0
    assert recall_at_k(retrieved, ["e"], k=5) == 1.0


def test_sync_tools_is_idempotent_and_filters_disabled(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    init_database(cfg)

    qdrant = QdrantClient(":memory:")
    conn = get_connection(cfg.db_path)
    try:
        store = ToolVectorStore(client=qdrant, embedder=KeywordFakeEmbedder())
        tools = list_tools(conn)

        first_count = store.sync_tools(tools)
        second_count = store.sync_tools(tools)
        assert first_count == 15
        assert second_count == 15
        assert qdrant.count(store.collection_name).count == 15

        conn.execute("UPDATE tools SET enabled = 0 WHERE id = 'notes.delete_note'")
        conn.commit()

        hits = store.search(conn, "delete note", k=15)
        assert all(hit.tool.id != "notes.delete_note" for hit in hits)
    finally:
        conn.close()
        qdrant.close()


def test_search_respects_server_and_risk_filters(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    init_database(cfg)

    qdrant = QdrantClient(":memory:")
    conn = get_connection(cfg.db_path)
    try:
        store = ToolVectorStore(client=qdrant, embedder=KeywordFakeEmbedder())
        store.sync_tools(list_tools(conn))

        sql_hits = store.search(conn, "select table", k=10, server_id="sql")
        assert len(sql_hits) == 3
        assert all(hit.tool.server_id == "sql" for hit in sql_hits)

        destructive_hits = store.search(conn, "delete", k=10, risk_level="destructive")
        assert {hit.tool.id for hit in destructive_hits} == {
            "notes.delete_note",
            "issues.delete_issue",
        }
    finally:
        conn.close()
        qdrant.close()


def test_fastapi_registry_search_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOLMESH_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TOOLMESH_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.delenv("QDRANT_URL", raising=False)
    monkeypatch.delenv("QDRANT_PATH", raising=False)

    with TestClient(app) as client:
        resp = client.get("/registry/search", params={"q": "run read-only SQL query", "k": 3})
        assert resp.status_code == 200
        hits = resp.json()
        assert len(hits) == 3
        assert hits[0]["tool"]["id"] == "sql.run_select_query"
        assert "risk_level" in hits[0]["tool"]
        assert "input_schema" in hits[0]["tool"]

        bad = client.get("/registry/search", params={"q": ""})
        assert bad.status_code == 422


def test_retrieval_benchmark_40_queries(tmp_path: Path) -> None:
    queries = load_queries()
    assert len(queries) == 40

    cfg = _make_settings(tmp_path)
    init_database(cfg)

    qdrant = QdrantClient(":memory:")
    conn = get_connection(cfg.db_path)
    try:
        store = ToolVectorStore(client=qdrant, embedder=FastEmbedder())
        store.sync_tools(list_tools(conn))
        report = evaluate_retrieval(store, conn, queries)

        assert report["total_queries"] == 40
        assert report["recall"]["@5"] >= 0.85
    finally:
        conn.close()
        qdrant.close()
