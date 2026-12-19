"""Operation and system logging.

Operation events go to logs/operation.log; system events and errors go to logs/system.log.
Each entry is appended directly to the file so that the configured paths are always honoured.
"""
import datetime
import logging
import os
import sys
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()


def _write(path, level, message):
    """Append one line to the given log file. Never raises."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{timestamp} | {logging.getLevelName(level)} | {message}\n"
        with _lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
    except Exception as exc:  # Logging must never crash the program.
        try:
            sys.stderr.write(f"Warning: could not write log file {path}: {exc}\n")
        except Exception:
            pass


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...)."""
    _write(FILE_PATHS["operation_log"], logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _write(FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
