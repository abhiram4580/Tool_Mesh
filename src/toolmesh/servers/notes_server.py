from typing import Any

from mcp.server import MCPServer

from toolmesh.logging_config import get_logger, setup_logging
from toolmesh.servers.mock_store import load_state, save_state

# Explicit name ensures `python -m ...` (__main__) still logs under the 'toolmesh' hierarchy.
logger = get_logger("toolmesh.servers.notes_server")
mcp = MCPServer("notes")


@mcp.tool()
def create_note(title: str, body: str, tags: list[str] | None = None) -> dict[str, Any]:
    """Create a new note with a title, body text, and optional tags."""
    state = load_state()
    note_id = f"note-{state['next_note_num']}"
    state["next_note_num"] += 1

    note = {
        "id": note_id,
        "title": title,
        "body": body,
        "tags": tags or [],
    }
    state["notes"].append(note)
    save_state(state)
    logger.info("Created note %s", note_id)
    return note


@mcp.tool()
def get_note(note_id: str) -> dict[str, Any]:
    """Fetch a single note by its note ID (for example, 'note-1')."""
    state = load_state()
    for note in state["notes"]:
        if note["id"] == note_id:
            return note
    raise ValueError(f"Note '{note_id}' not found.")


@mcp.tool()
def search_notes(query: str) -> list[dict[str, Any]]:
    """Search notes by keyword across note titles, bodies, and tags."""
    needle = query.strip().lower()
    if not needle:
        return []

    state = load_state()
    matches = []
    for note in state["notes"]:
        haystack = " ".join([note["title"], note["body"], *note["tags"]]).lower()
        if needle in haystack:
            matches.append(note)
    return matches


@mcp.tool()
def list_notes(tag: str | None = None) -> list[dict[str, Any]]:
    """List all notes, optionally filtered by a tag."""
    state = load_state()
    notes = state["notes"]
    if tag is None:
        return notes

    wanted = tag.strip().lower()
    return [n for n in notes if any(t.lower() == wanted for t in n["tags"])]


@mcp.tool()
def delete_note(note_id: str) -> dict[str, str]:
    """Permanently delete a note by its note ID."""
    state = load_state()
    remaining = [n for n in state["notes"] if n["id"] != note_id]
    if len(remaining) == len(state["notes"]):
        logger.warning("Cannot delete missing note %s", note_id)
        raise ValueError(f"Note '{note_id}' not found.")

    state["notes"] = remaining
    save_state(state)
    logger.info("Deleted note %s", note_id)
    return {"deleted": note_id}


if __name__ == "__main__":
    setup_logging()
    mcp.run(transport="stdio")
