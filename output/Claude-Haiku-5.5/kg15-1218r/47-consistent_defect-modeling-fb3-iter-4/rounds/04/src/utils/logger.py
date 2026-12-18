"""Operation and system logging written to the logs directory."""
import datetime
import os
import threading

from config import settings as _settings_module

FILE_PATHS = _settings_module.FILE_PATHS
_ORIGINAL_FILE_PATHS = FILE_PATHS
_DEFAULT_OPERATION_LOG = _settings_module.FILE_PATHS["operation_log"]
_DEFAULT_SYSTEM_LOG = _settings_module.FILE_PATHS["system_log"]
_write_lock = threading.Lock()


def _paths() -> dict:
    """Return the active path mapping, honouring replacements in either module."""
    if FILE_PATHS is not _ORIGINAL_FILE_PATHS:
        return FILE_PATHS
    return _settings_module.FILE_PATHS


def _log_file(key: str, default_name: str, default_path: str) -> str:
    """Resolve a log file path at write time.

    An explicitly changed operation_log/system_log entry wins; otherwise the file is
    placed inside the configured log_dir.
    """
    paths = _paths()
    explicit = paths.get(key)
    if explicit and explicit != default_path:
        return explicit
    log_dir = paths.get("log_dir") or os.path.dirname(explicit or default_path)
    return os.path.join(log_dir, default_name)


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
    """Record a business operation (login, borrow, data modification, ...) in operation.log."""
    user_text = user if user else "anonymous"
    line = f"{_timestamp()} | OPERATION={operation} | USER={user_text} | {content}"
    return _append(_log_file("operation_log", "operation.log", _DEFAULT_OPERATION_LOG), line)


def log_system_event(event: str, content: str) -> bool:
    """Record a system event in system.log."""
    return _append(_log_file("system_log", "system.log", _DEFAULT_SYSTEM_LOG),
                   f"{_timestamp()} | INFO | {event} | {content}")


def log_error(operation: str, content: str) -> bool:
    """Record an error or exception in system.log."""
    return _append(_log_file("system_log", "system.log", _DEFAULT_SYSTEM_LOG),
                   f"{_timestamp()} | ERROR | {operation} | {content}")
