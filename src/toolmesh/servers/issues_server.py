from typing import Any

from mcp.server import MCPServer

from toolmesh.logging_config import get_logger, setup_logging
from toolmesh.servers.mock_store import load_state, save_state

# Explicit name ensures `python -m ...` (__main__) still logs under the 'toolmesh' hierarchy.
logger = get_logger("toolmesh.servers.issues_server")
VALID_STATUSES = {"open", "in_progress", "closed"}
VALID_PRIORITIES = {"low", "medium", "high"}

mcp = MCPServer("issues")


def _find_issue(state: dict[str, Any], issue_id: str) -> dict[str, Any]:
    for issue in state["issues"]:
        if issue["id"] == issue_id:
            return issue
    raise ValueError(f"Issue '{issue_id}' not found.")


@mcp.tool()
def create_issue(
    title: str,
    description: str,
    priority: str = "medium",
) -> dict[str, Any]:
    """Create a new issue ticket with title, description, and priority (low, medium, high)."""
    if priority not in VALID_PRIORITIES:
        raise ValueError(f"Invalid priority '{priority}'. Choose from: {sorted(VALID_PRIORITIES)}.")

    state = load_state()
    issue_id = f"iss-{state['next_issue_num']}"
    state["next_issue_num"] += 1

    issue = {
        "id": issue_id,
        "title": title,
        "description": description,
        "status": "open",
        "priority": priority,
        "comments": [],
        "resolution": None,
    }
    state["issues"].append(issue)
    save_state(state)
    logger.info("Created issue %s (priority=%s)", issue_id, priority)
    return issue


@mcp.tool()
def list_issues(
    status: str | None = None,
    priority: str | None = None,
) -> list[dict[str, Any]]:
    """List issue tickets, optionally filtered by status or priority."""
    state = load_state()
    results = state["issues"]
    if status is not None:
        results = [i for i in results if i["status"] == status]
    if priority is not None:
        results = [i for i in results if i["priority"] == priority]
    return results


@mcp.tool()
def get_issue(issue_id: str) -> dict[str, Any]:
    """Get full details and comments for an issue by its ID (for example, 'iss-1')."""
    state = load_state()
    return _find_issue(state, issue_id)


@mcp.tool()
def update_issue_status(issue_id: str, status: str) -> dict[str, Any]:
    """Update an issue's status to open, in_progress, or closed."""
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Choose from: {sorted(VALID_STATUSES)}.")

    state = load_state()
    issue = _find_issue(state, issue_id)
    issue["status"] = status
    save_state(state)
    logger.info("Updated issue %s status -> %s", issue_id, status)
    return issue


@mcp.tool()
def add_comment(issue_id: str, author: str, body: str) -> dict[str, Any]:
    """Add a comment to an existing issue ticket."""
    state = load_state()
    issue = _find_issue(state, issue_id)
    comment = {"author": author, "body": body}
    issue["comments"].append(comment)
    save_state(state)
    return issue


@mcp.tool()
def close_issue(issue_id: str, resolution: str = "resolved") -> dict[str, Any]:
    """Close an issue ticket and record its resolution note."""
    state = load_state()
    issue = _find_issue(state, issue_id)
    issue["status"] = "closed"
    issue["resolution"] = resolution
    save_state(state)
    logger.info("Closed issue %s", issue_id)
    return issue


@mcp.tool()
def delete_issue(issue_id: str) -> dict[str, str]:
    """Permanently delete an issue ticket by its ID."""
    state = load_state()
    remaining = [i for i in state["issues"] if i["id"] != issue_id]
    if len(remaining) == len(state["issues"]):
        logger.warning("Cannot delete missing issue %s", issue_id)
        raise ValueError(f"Issue '{issue_id}' not found.")

    state["issues"] = remaining
    save_state(state)
    logger.info("Deleted issue %s", issue_id)
    return {"deleted": issue_id}


if __name__ == "__main__":
    setup_logging()
    mcp.run(transport="stdio")
