import copy
import json
import os
from pathlib import Path
from typing import Any

from toolmesh.config import get_settings

DEFAULT_MOCK_STATE: dict[str, Any] = {
    "next_note_num": 4,
    "next_issue_num": 5,
    "notes": [
        {
            "id": "note-1",
            "title": "Q4 Release Checklist",
            "body": "Verify database migrations, run smoke tests, and check health endpoints before tagging.",
            "tags": ["ops", "release"],
        },
        {
            "id": "note-2",
            "title": "Developer Onboarding",
            "body": "Install uv, run pytest, and review the ToolMesh gateway policy rules.",
            "tags": ["engineering", "docs"],
        },
        {
            "id": "note-3",
            "title": "Acme Corp Call Summary",
            "body": "Acme reported slow CSV exports and asked for invoice filtering by date.",
            "tags": ["customer", "acme"],
        },
    ],
    "issues": [
        {
            "id": "iss-1",
            "title": "Fix checkout timeout on large carts",
            "description": "Orders with more than 50 line items hit a 504 gateway timeout.",
            "status": "open",
            "priority": "high",
            "comments": [],
            "resolution": None,
        },
        {
            "id": "iss-2",
            "title": "Add CSV export to orders dashboard",
            "description": "Allow ops users to download filtered order rows as CSV.",
            "status": "in_progress",
            "priority": "medium",
            "comments": [
                {"author": "sam", "body": "Drafted streaming CSV endpoint."}
            ],
            "resolution": None,
        },
        {
            "id": "iss-3",
            "title": "Document API rate limits",
            "description": "Add per-minute gateway quota details to developer docs.",
            "status": "open",
            "priority": "low",
            "comments": [],
            "resolution": None,
        },
        {
            "id": "iss-4",
            "title": "Fix login callback redirect loop",
            "description": "Trailing slash mismatch caused endless redirects on sign-in.",
            "status": "closed",
            "priority": "high",
            "comments": [
                {"author": "lee", "body": "Normalized callback path and verified."}
            ],
            "resolution": "fixed",
        },
    ],
}


def _state_path() -> Path:
    return get_settings().mock_state_path


def save_state(state: dict[str, Any], path: Path | None = None) -> None:
    target = path or _state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Atomic replace avoids partial reads if another process reads right after.
    tmp_path = target.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp_path, target)


def load_state(path: Path | None = None) -> dict[str, Any]:
    target = path or _state_path()
    if not target.exists():
        initial = copy.deepcopy(DEFAULT_MOCK_STATE)
        save_state(initial, target)
        return initial
    return json.loads(target.read_text(encoding="utf-8"))


def reset_mock_state(path: Path | None = None) -> dict[str, Any]:
    """Reset notes and issues back to their deterministic starter records."""
    fresh = copy.deepcopy(DEFAULT_MOCK_STATE)
    save_state(fresh, path)
    return fresh
