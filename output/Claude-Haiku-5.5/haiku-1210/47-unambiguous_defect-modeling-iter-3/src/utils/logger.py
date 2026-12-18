"""System logging to logs/system.log with simple operation/event/error helpers."""
import logging
import os
import sys

from config.settings import LOG_DIR, LOG_FILE

_logger = logging.getLogger("library_system")


def _setup_logger() -> None:
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        fallback = logging.StreamHandler(sys.stderr)
        fallback.setLevel(logging.WARNING)
        fallback.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(fallback)
        print(f"Warning: log file unavailable ({exc.strerror or exc}); logging to console only.",
              file=sys.stderr)


def _write(level: int, text: str) -> None:
    try:
        _logger.log(level, text)
    except Exception:
        pass  # logging must never break the application


def log_operation(operation: str, user, content: str) -> None:
    """Record a user-level key operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, database mode, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


_setup_logger()
