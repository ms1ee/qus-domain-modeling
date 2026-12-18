"""System logging: operations, system events, and errors go to logs/system.log."""

import logging
import os

from config import settings

_logger = None


def _get_logger() -> logging.Logger:
    """Create (once) and return the shared application logger."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(settings.LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(settings.LOG_FILE, encoding="utf-8")
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level: int, message: str) -> None:
    """Write a message without ever raising to the caller."""
    try:
        _get_logger().log(level, message)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content) -> None:
    """Record a key business operation (login, borrow, data modification...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event (startup, backup, restore...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines=20):
    """Return the last ``lines`` log lines, [] if empty, or None on file errors."""
    try:
        with open(settings.LOG_FILE, "r", encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except FileNotFoundError:
        return []
    except PermissionError:
        log_error("read logs", "permission denied")
        return None
    except OSError as exc:
        log_error("read logs", str(exc))
        return None
