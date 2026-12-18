"""Operation, event and error logging to logs/system.log."""
import os
import sys
import threading
from datetime import datetime

from config.settings import FILE_PATHS

_LOCK = threading.Lock()


def _write(level, operation, user, content):
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        user_text = "-" if user in (None, "") else str(user)
        text = " ".join(str(content).splitlines())
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {level:<6} | {operation} | user={user_text} | {text}\n"
        with _LOCK:
            with open(FILE_PATHS["log_file"], "a", encoding="utf-8") as handle:
                handle.write(line)
        return True
    except OSError as exc:
        sys.stderr.write(f"[logger] Unable to write to log file: {exc}\n")
        return False


def log_operation(operation, user, content):
    """Record a user operation (login, borrow, data modification, ...)."""
    return _write("INFO", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    return _write("SYSTEM", event, None, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    return _write("ERROR", operation, None, content)


def read_logs(limit=50):
    """Return the last `limit` log lines, [] if no log exists, or None on I/O failure."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        return []
    except OSError as exc:
        sys.stderr.write(f"[logger] Unable to read log file: {exc}\n")
        return None
    return lines[-limit:]
