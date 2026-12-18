"""Logging and auditing helpers writing to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

LOG_DIR = FILE_PATHS["log_dir"]
LOG_FILE = os.path.join(LOG_DIR, "system.log")
_LOGGER_NAME = "library_system"


def _build_logger() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _write(level: int, text: str) -> None:
    try:
        _logger.log(level, text)
    except Exception:
        pass


def log_operation(operation, user, content) -> None:
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event (startup, backup, configuration...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
