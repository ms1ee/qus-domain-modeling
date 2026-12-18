"""System logging to logs/system.log."""
import logging
import os
import sys
import threading

from config import settings

_logger = None
_logger_lock = threading.Lock()


def _get_logger() -> logging.Logger:
    """Create the shared logger lazily so that a missing log directory never crashes the program."""
    global _logger
    with _logger_lock:
        if _logger is None:
            logger = logging.getLogger("library_system")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                sys.stderr.write(f"Warning: log file unavailable ({exc}).\n")
            _logger = logger
        return _logger


def _write(level: int, message: str) -> None:
    try:
        _get_logger().log(level, message)
    except Exception:  # Logging must never break the application.
        pass


def log_operation(operation, user, content) -> None:
    """Record a user-level operation."""
    user_id = getattr(user, "student_id", user) or "anonymous"
    _write(logging.INFO, f"OPERATION | {operation} | user={user_id} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
