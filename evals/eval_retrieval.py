import json
from pathlib import Path
import sqlite3
import tempfile
from typing import Any

from qdrant_client import QdrantClient

from toolmesh.config import Settings
from toolmesh.db.database import get_connection, init_database
from toolmesh.registry.repository import list_tools
from toolmesh.registry.vector_store import FastEmbedder, ToolVectorStore

DEFAULT_QUERIES_PATH = Path(__file__).with_name("retrieval_queries.json")


def recall_at_k(retrieved_ids: list[str], expected_ids: list[str], k: int) -> float:
    """Fraction of expected tools found within the top-k retrieved tool IDs."""
    if not expected_ids:
        return 1.0
    top_k = set(retrieved_ids[:k])
    hits = sum(1 for tool_id in expected_ids if tool_id in top_k)
    return hits / len(expected_ids)


def load_queries(path: Path = DEFAULT_QUERIES_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_retrieval(
    vector_store: ToolVectorStore,
    conn: sqlite3.Connection,
    queries: list[dict[str, Any]],
    ks: tuple[int, ...] = (1, 3, 5),
) -> dict[str, Any]:
    """Compute average recall@k across all queries and collect top-k misses."""
    max_k = max(ks)
    totals = {k: 0.0 for k in ks}
    misses: list[dict[str, Any]] = []

    for item in queries:
        hits = vector_store.search(conn, item["query"], k=max_k)
        retrieved_ids = [hit.tool.id for hit in hits]
        expected_ids = item["expected_tools"]

        for k in ks:
            totals[k] += recall_at_k(retrieved_ids, expected_ids, k)

        if recall_at_k(retrieved_ids, expected_ids, max_k) < 1.0:
            misses.append(
                {
                    "id": item["id"],
                    "query": item["query"],
                    "expected": expected_ids,
                    "retrieved": retrieved_ids,
                }
            )

    count = len(queries) or 1
    return {
        "total_queries": len(queries),
        "recall": {f"@{k}": round(totals[k] / count, 4) for k in ks},
        f"misses_at_{max_k}": misses,
    }


def run_benchmark(queries_path: Path = DEFAULT_QUERIES_PATH) -> dict[str, Any]:
    """Run the retrieval benchmark against an isolated SQLite + in-memory Qdrant store."""
    queries = load_queries(queries_path)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        cfg = Settings(
            data_dir=tmp_dir,
            db_path=tmp_dir / "toolmesh.db",
            sample_db_path=tmp_dir / "sample.db",
            mock_state_path=tmp_dir / "mock_state.json",
            log_dir=tmp_dir / "logs",
            log_level="WARNING",
        )
        init_database(cfg)

        qdrant = QdrantClient(":memory:")
        try:
            store = ToolVectorStore(client=qdrant, embedder=FastEmbedder())
            conn = get_connection(cfg.db_path)
            try:
                store.sync_tools(list_tools(conn))
                return evaluate_retrieval(store, conn, queries)
            finally:
                conn.close()
        finally:
            qdrant.close()


def main() -> None:
    report = run_benchmark()
    print(f"Evaluated {report['total_queries']} queries:")
    for label, score in report["recall"].items():
        print(f"  Recall{label}: {score:.1%}")

    misses = report["misses_at_5"]
    if misses:
        print(f"\nMisses at @5 ({len(misses)}):")
        for miss in misses:
            print(f"  - [{miss['id']}] {miss['query']}")
            print(f"      expected:  {miss['expected']}")
            print(f"      retrieved: {miss['retrieved']}")
    else:
        print("\nAll expected tools retrieved within top 5!")


if __name__ == "__main__":
    main()
