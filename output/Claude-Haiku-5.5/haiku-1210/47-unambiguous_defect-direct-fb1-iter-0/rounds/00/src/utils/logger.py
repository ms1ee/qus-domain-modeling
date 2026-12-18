"""System logging to logs/system.log."""

import sys
import threading
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories

_LOCK = threading.Lock()


def _write(level, operation, user, content):
    try:
        ensure_directories()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        message = " ".join(str(content).splitlines())
        line = f"{timestamp} | {level} | {operation} | user={user or '-'} | {message}\n"
        with _LOCK:
            with open(FILE_PATHS["log_file"], "a", encoding="utf-8") as handle:
                handle.write(line)
        return True
    except OSError as exc:
        print(f"[logger] could not write log entry: {exc}", file=sys.stderr)
        return False


def log_operation(operation, user, content):
    """Record a user-level operation."""
    return _write("OPERATION", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event."""
    return _write("SYSTEM", event, None, content)


def log_error(operation, content):
    """Record an error or exception."""
    return _write("ERROR", operation, None, content)


def read_recent_logs(count=10):
    """Return the last `count` log lines, [] if no log exists, None on read failure."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()
        return [line.rstrip("\n") for line in lines[-count:]]
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        print(f"[logger] could not read log file: {exc}", file=sys.stderr)
        return None
