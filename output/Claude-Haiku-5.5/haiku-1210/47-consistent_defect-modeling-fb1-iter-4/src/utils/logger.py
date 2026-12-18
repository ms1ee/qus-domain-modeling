"""Operation and system logging utilities."""

import datetime
import threading

from config.settings import FILE_PATHS, ensure_directories

_write_lock = threading.Lock()


def _timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clean(text):
    return " ".join(str(text).split())


def _append(path_key, line):
    """Append a line to a log file. Returns False instead of raising on file errors."""
    try:
        ensure_directories()
        with _write_lock:
            with open(FILE_PATHS[path_key], "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return True
    except (FileNotFoundError, PermissionError, OSError) as exc:
        print(f"[warning] Could not write to log file: {exc}")
        return False


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification, ...) in logs/operation.log."""
    line = (f"{_timestamp()} | USER={_clean(user or 'anonymous')} | "
            f"OP={_clean(operation)} | {_clean(content)}")
    return _append("operation_log", line)


def log_system_event(event, content):
    """Record a system event in logs/system.log."""
    return _append("system_log", f"{_timestamp()} | INFO | {_clean(event)} | {_clean(content)}")


def log_error(operation, content):
    """Record an exception or error in logs/system.log."""
    return _append("system_log", f"{_timestamp()} | ERROR | {_clean(operation)} | {_clean(content)}")
