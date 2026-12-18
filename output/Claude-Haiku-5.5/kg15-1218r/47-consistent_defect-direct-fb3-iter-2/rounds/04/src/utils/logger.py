"""Operation and system logging.

Operation records go to logs/operation.log and are also mirrored to logs/system.log.
System events and errors go to logs/system.log. Each write opens the file in append
mode so records are never lost if the log directory is recreated at runtime.
"""

import logging
import os
from datetime import datetime

from config.settings import FILE_PATHS

_current_actor = "anonymous"


def set_current_actor(student_id):
    """Remember who is currently logged in so services can attribute log entries."""
    global _current_actor
    _current_actor = student_id or "anonymous"


def get_current_actor():
    return _current_actor


def _append(filename, line):
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, filename), "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError as exc:
        print(f"Warning: cannot write to {filename}: {exc}")


def _write(level, category, message, to_operation=False):
    # Logging must never crash the program.
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{timestamp} | {logging.getLevelName(level)} | {message}"
        if to_operation:
            _append("operation.log", line)
        _append("system.log", f"{line} | {category}" if category else line)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification...)."""
    _write(logging.INFO, "operation",
           f"user={user} | operation={operation} | {content}", to_operation=True)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    _write(logging.INFO, "system", f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(logging.ERROR, "error", f"error in {operation} | {content}")
