"""Operation and system logging.

Operations are written to <log_dir>/operation.log and also to <log_dir>/system.log
(PRD 3.4: all key operations and exceptions are logged to logs/system.log).
Errors and system events are written to <log_dir>/system.log.
"""
import datetime
import os
import threading

from config.settings import FILE_PATHS

_write_lock = threading.Lock()


def _write(file_name, level, text):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} | {level} | {text}\n"
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        with _write_lock:
            with open(os.path.join(log_dir, file_name), "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass  # logging must never crash the application


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification, ...)."""
    text = f"user={user} | operation={operation} | content={content}"
    _write("operation.log", "INFO", text)
    _write("system.log", "INFO", f"operation {text}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, schema checks, ...)."""
    _write("system.log", "INFO", f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("system.log", "ERROR", f"error in {operation} | {content}")
