"""File-based logging for operations, system events and errors."""
import datetime
import os
import threading

from config.settings import FILE_PATHS

_write_lock = threading.Lock()


def _timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _user_label(user):
    if user is None:
        return "anonymous"
    return str(getattr(user, "student_id", user))


def _append(file_name, line):
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, file_name)
        with _write_lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return True
    except OSError as exc:
        print(f"[warning] Unable to write log file ({exc.__class__.__name__}).")
        return False


def log_operation(operation, user, content):
    """Record a user operation in logs/operation.log and the audit trail in logs/system.log."""
    line = f"{_timestamp()} | INFO | user={_user_label(user)} | operation={operation} | {content}"
    ok_operation = _append("operation.log", line)
    ok_system = _append("system.log", line)
    return ok_operation and ok_system


def log_system_event(event, content):
    """Record a system event in logs/system.log."""
    return _append("system.log", f"{_timestamp()} | INFO | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error in logs/system.log."""
    return _append("system.log", f"{_timestamp()} | ERROR | operation={operation} | {content}")
