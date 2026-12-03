import asyncio
import logging
import os
from pathlib import Path
import sys

from mcp import Client, StdioServerParameters

from toolmesh.logging_config import get_logger, setup_logging


def _close_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_setup_logging_writes_file_and_uses_stderr(tmp_path: Path) -> None:
    logger = setup_logging(log_dir=tmp_path, level="DEBUG")
    try:
        mod_logger = get_logger("toolmesh.sample_debug")
        mod_logger.debug("debug trace message")

        for handler in logger.handlers:
            handler.flush()

        log_file = tmp_path / "toolmesh.log"
        assert log_file.exists()
        assert "debug trace message" in log_file.read_text(encoding="utf-8")

        stream_handlers = [
            h for h in logger.handlers if type(h) is logging.StreamHandler
        ]
        assert len(stream_handlers) == 1
        assert stream_handlers[0].stream is sys.stderr
    finally:
        _close_handlers(logger)


def test_setup_logging_avoids_duplicate_handlers(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, level="INFO")
    logger = setup_logging(log_dir=tmp_path, level="DEBUG")
    try:
        assert len(logger.handlers) == 2
    finally:
        _close_handlers(logger)


def test_stdio_mcp_server_logs_to_file_without_breaking_stdio(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    env = dict(os.environ)
    env["TOOLMESH_DATA_DIR"] = str(tmp_path)
    env["TOOLMESH_LOG_DIR"] = str(log_dir)

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "toolmesh.servers.sql_server"],
        env=env,
    )

    async def run() -> None:
        async with Client(params) as client:
            blocked = await client.call_tool("run_select_query", {"query": "DELETE FROM orders"})
            assert blocked.is_error

    asyncio.run(run())

    log_file = log_dir / "toolmesh.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "Blocked non-SELECT SQL query" in content
