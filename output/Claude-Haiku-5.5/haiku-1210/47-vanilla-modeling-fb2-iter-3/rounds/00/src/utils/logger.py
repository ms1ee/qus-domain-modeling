"""File-based system logging (written to logs/system.log)."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_handler_ready = False


def _ensure_handler() -> bool:
    global _handler_ready
    if _handler_ready:
        return True
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(os.path.join(log_dir, "system.log"), encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
        _handler_ready = True
    except OSError as exc:
        print(f"Warning: system log is unavailable ({exc}).")
        return False
    return True


def _write(level: int, message: str) -> None:
    if _ensure_handler():
        _logger.log(level, message)


def log_operation(operation: str, user, content: str) -> None:
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or '-'} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, notifications...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
