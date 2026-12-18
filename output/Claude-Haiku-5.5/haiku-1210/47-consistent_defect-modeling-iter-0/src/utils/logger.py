"""Operation and system logging.

Operation events (login, borrowing, data modification) go to logs/operation.log.
System events and errors go to logs/system.log.
"""
from __future__ import annotations

import logging

from config.settings import FILE_PATHS, ensure_directories

_LOGGERS: dict[str, logging.Logger] = {}


def _get_logger(name: str, path: str) -> logging.Logger:
    if name in _LOGGERS:
        return _LOGGERS[name]
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            ensure_directories()
            handler: logging.Handler = logging.FileHandler(path, encoding="utf-8")
        except OSError:
            # Fall back to the console if the log file cannot be opened.
            handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    _LOGGERS[name] = logger
    return logger


def log_operation(operation: str, user: str | None, content: str) -> None:
    """Record a key business operation in logs/operation.log."""
    _get_logger("operation", FILE_PATHS["operation_log"]).info(
        "op=%s | user=%s | %s", operation, user or "-", content
    )


def log_system_event(event: str, content: str) -> None:
    """Record a system event in logs/system.log."""
    _get_logger("system", FILE_PATHS["system_log"]).info("event=%s | %s", event, content)


def log_error(operation: str, content: str) -> None:
    """Record an error or exception in logs/system.log."""
    _get_logger("system", FILE_PATHS["system_log"]).error("error in %s | %s", operation, content)
