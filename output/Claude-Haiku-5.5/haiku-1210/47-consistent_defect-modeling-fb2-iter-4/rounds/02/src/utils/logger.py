"""Operation and system logging. Log files live in the directory given by FILE_PATHS["log_dir"]."""
import os
import threading
from datetime import datetime

from config.settings import FILE_PATHS

OPERATION_LOG_NAME = "operation.log"
SYSTEM_LOG_NAME = "system.log"

_lock = threading.Lock()


def _write(file_name, level, message):
    """Append one line to a log file. Never raises, so logging cannot crash the program."""
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, file_name)
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {level} | {message}\n"
        with _lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
    except Exception as exc:  # logging failures must not stop the application
        print(f"Warning: could not write log entry: {exc}")


def log_operation(operation, user, content):
    """Record a business operation in operation.log and in the system log (audit trail)."""
    message = f"user={user or 'anonymous'} | operation={operation} | {content}"
    _write(OPERATION_LOG_NAME, "INFO", message)
    _write(SYSTEM_LOG_NAME, "INFO", f"audit | {message}")


def log_system_event(event, content):
    """Record a system event such as start-up, shutdown or backups."""
    _write(SYSTEM_LOG_NAME, "INFO", f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition in the system log."""
    _write(SYSTEM_LOG_NAME, "ERROR", f"operation={operation} | {content}")
