"""System logging: operations, system events and errors go to logs/system.log."""
import os
import threading
from datetime import datetime

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"
_lock = threading.Lock()


def _user_label(user):
    if isinstance(user, dict):
        user = user.get("StudentId")
    return str(user) if user else "-"


def _log_path():
    return os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME)


def _write(level, operation, user, content):
    text = str(content).replace("\r", " ").replace("\n", " ")
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {level:<9} | {operation} | user={user} | {text}"
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        with _lock:
            with open(_log_path(), "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return True
    except OSError:
        return False


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    return _write("OPERATION", operation, _user_label(user), content)


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    return _write("SYSTEM", event, "system", content)


def log_error(operation, content):
    """Record an exception or error condition."""
    return _write("ERROR", operation, "-", content)


def read_recent_logs(limit=30):
    """Return the last `limit` log lines, or an empty list if unavailable."""
    try:
        with open(_log_path(), "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return []
    return [line.rstrip("\n") for line in lines[-limit:]]
