"""System logging to logs/system.log."""

import logging

from config.settings import FILE_PATHS, ensure_directories

_logger: logging.Logger | None = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                ensure_directories()
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(handler)
            except OSError:
                logger.addHandler(logging.NullHandler())
        _logger = logger
    return _logger


def log_operation(operation: str, user: str, content: str) -> None:
    """Record a key business operation performed by a user."""
    _get_logger().info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event."""
    _get_logger().info("SYSTEM | %s | %s", event, content)


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _get_logger().error("ERROR | %s | %s", operation, content)
