"""Logging helpers writing to logs/operation.log and logs/system.log.

Each record is appended directly to the file (creating the directory if needed),
so records are never lost because a handler was created before the directory existed.
"""
import datetime
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()


def _timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _append(path, line):
    try:
        with _lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
    except OSError as exc:
        print(f"Warning: could not write log file {path}: {exc}")


def log_operation(operation, user, content):
    """Record a key business operation with operation time, user and content."""
    line = (f"{_timestamp()} | INFO | operation={operation} | "
            f"user={user or 'anonymous'} | content={content}")
    _append(FILE_PATHS["operation_log"], line)
    _append(FILE_PATHS["system_log"], line)


def log_system_event(event, content):
    """Record a system-level event (startup, database status, backups...)."""
    _append(FILE_PATHS["system_log"], f"{_timestamp()} | INFO | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _append(FILE_PATHS["system_log"], f"{_timestamp()} | ERROR | operation={operation} | {content}")
