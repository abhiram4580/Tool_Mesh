import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys

from toolmesh.config import get_settings

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    log_dir: Path | None = None,
    level: str | None = None,
    log_filename: str = "toolmesh.log",
) -> logging.Logger:
    """Configure the 'toolmesh' logger with file rotation and stderr output."""
    settings = get_settings()
    target_dir = log_dir or settings.log_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    level_name = (level or settings.log_level).upper()
    numeric_level = getattr(logging, level_name, logging.INFO)

    logger = logging.getLogger("toolmesh")
    logger.setLevel(numeric_level)
    logger.propagate = False

    # Close and replace existing handlers so reloads/tests never duplicate log lines.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    file_handler = RotatingFileHandler(
        target_dir / log_filename,
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)

    # Always log to stderr—stdio MCP servers reserve stdout for JSON-RPC frames.
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(numeric_level)
    stderr_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stderr_handler)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a module logger under the configured 'toolmesh' hierarchy."""
    return logging.getLogger(name)
