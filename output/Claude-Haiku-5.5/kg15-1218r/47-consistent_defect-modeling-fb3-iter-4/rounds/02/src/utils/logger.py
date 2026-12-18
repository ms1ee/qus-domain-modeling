"""Operation and system logging written to the logs directory."""
import datetime
import os
import threading

from config import settings
from config import settings as _settings_module

FILE_PATHS = settings.FILE_PATHS
_ORIGINAL_FILE_PATHS = FILE_PATHS
_write_lock = threading.Lock()


def _paths() -> dict:
    """Return the active path mapping, honouring replacements in either module."""
    if FILE_PATHS is not _ORIGINAL_FILE_PATHS:
        return FILE_PATHS
    return _settings_module.FILE_PATHS


def _timestamp() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _append(path: str, line: str) -> bool:
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with _write_lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
                handle.flush()
        return True
    except OSError:
        # Logging must never crash the application.
        return False


def log_operation(operation: str, user: str | None, content: str) -> bool:
    """Record a business operation (login, borrow, data modification, ...) in logs/operation.log."""
    user_text = user if user else "anonymous"
    line = f"{_timestamp()} | OPERATION={operation} | USER={user_text} | {content}"
    return _append(_paths()["operation_log"], line)


def log_system_event(event: str, content: str) -> bool:
    """Record a system event in logs/system.log."""
    return _append(_paths()["system_log"], f"{_timestamp()} | INFO | {event} | {content}")


def log_error(operation: str, content: str) -> bool:
    """Record an error or exception in logs/system.log."""
    return _append(_paths()["system_log"], f"{_timestamp()} | ERROR | {operation} | {content}")
