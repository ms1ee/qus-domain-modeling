"""System logging: operation, event and error logs written to logs/system.log."""

import logging
import os
from typing import List, Optional

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _configure() -> None:
    """Attach a file handler once. Falls back to a null handler if the file cannot be opened."""
    if _logger.handlers:
        return
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler: logging.Handler = logging.FileHandler(
            os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME), encoding="utf-8"
        )
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    _logger.addHandler(handler)


_configure()


def _write(level: int, text: str) -> None:
    try:
        _logger.log(level, text)
    except Exception:  # Logging must never crash the program
        pass


def log_operation(operation: str, user: Optional[str], content: str) -> None:
    """Record a key business operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, initialization, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines: int = 20) -> Optional[List[str]]:
    """Return the last `lines` log lines, or None if the file cannot be read."""
    path = os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except FileNotFoundError:
        return None
    except PermissionError:
        log_error("READ_LOG", "Permission denied reading log file")
        return None
    except (OSError, UnicodeDecodeError) as exc:
        log_error("READ_LOG", str(exc))
        return None
