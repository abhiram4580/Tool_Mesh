from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_path: Path
    sample_db_path: Path
    mock_state_path: Path
    log_dir: Path
    log_level: str
    qdrant_url: str | None = None
    qdrant_path: Path | None = None
    qdrant_collection: str = "toolmesh_tools"
    embedding_model: str = "BAAI/bge-small-en-v1.5"


def get_settings() -> Settings:
    """Load filesystem paths and service settings from env vars with local defaults."""
    load_dotenv()
    data_dir = Path(os.getenv("TOOLMESH_DATA_DIR", "data"))
    log_dir = Path(os.getenv("TOOLMESH_LOG_DIR", "logs"))
    qdrant_url = os.getenv("QDRANT_URL") or None
    qdrant_path_env = os.getenv("QDRANT_PATH")
    qdrant_path = Path(qdrant_path_env) if qdrant_path_env else (data_dir / "qdrant")
    return Settings(
        data_dir=data_dir,
        db_path=Path(os.getenv("TOOLMESH_DB_PATH", str(data_dir / "toolmesh.db"))),
        sample_db_path=Path(os.getenv("TOOLMESH_SAMPLE_DB_PATH", str(data_dir / "sample.db"))),
        mock_state_path=Path(os.getenv("TOOLMESH_MOCK_STATE_PATH", str(data_dir / "mock_state.json"))),
        log_dir=log_dir,
        log_level=os.getenv("TOOLMESH_LOG_LEVEL", "INFO").upper(),
        qdrant_url=qdrant_url,
        qdrant_path=qdrant_path,
        qdrant_collection=os.getenv("QDRANT_COLLECTION", "toolmesh_tools"),
        embedding_model=os.getenv("TOOLMESH_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
    )
