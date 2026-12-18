"""Operation, event and error logging written to logs/system.log."""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
_LOGGER = None


def _get_logger() -> logging.Logger:
    global _LOGGER
    with _LOCK:
        if _LOGGER is not None:
            return _LOGGER
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc}); file logging disabled.")
                logger.addHandler(logging.NullHandler())
        _LOGGER = logger
        return logger


def _write(level: int, message: str) -> None:
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation: str, user, content: str) -> None:
    """Record a user operation (login, borrow, data modification, ...)."""
    user_text = user if user else "anonymous"
    _write(logging.INFO, f"OPERATION | {operation} | user={user_text} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, schema init, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(limit: int = 20):
    """Return the last `limit` log lines, [] if no log yet, or None on file errors."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        return None
    return [line.rstrip("\n") for line in lines[-limit:]]
