"""Operation and system logging.

Operations are written to logs/operation.log and also to logs/system.log (section 3.4).
"""

import datetime
import os
import threading

from config.settings import FILE_PATHS

_write_lock = threading.Lock()
_actor = "system"


def set_actor(name):
    """Remember who is performing operations (set by the login session)."""
    global _actor
    _actor = str(name) if name else "system"


def get_actor():
    return _actor


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _append(path, line):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with _write_lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return True
    except OSError as exc:
        print(f"[WARNING] Could not write to log file: {exc.strerror or 'unknown error'}")
        return False


def _ensure_log_files():
    for key in ("operation_log", "system_log"):
        try:
            os.makedirs(os.path.dirname(FILE_PATHS[key]), exist_ok=True)
            with open(FILE_PATHS[key], "a", encoding="utf-8"):
                pass
        except OSError:
            pass


def log_operation(operation, user, content):
    """Record a business operation: time, user, operation and details (operation.log and system.log)."""
    line = f"{_now()} | user={user} | operation={operation} | {content}"
    ok_operation = _append(FILE_PATHS["operation_log"], line)
    ok_system = _append(FILE_PATHS["system_log"], f"{_now()} | INFO | {line}")
    return ok_operation and ok_system


def log_system_event(event, content):
    """Record a system-level event such as startup, shutdown or backup."""
    return _append(FILE_PATHS["system_log"], f"{_now()} | INFO | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    return _append(FILE_PATHS["system_log"], f"{_now()} | ERROR | operation={operation} | {content}")


_ensure_log_files()
