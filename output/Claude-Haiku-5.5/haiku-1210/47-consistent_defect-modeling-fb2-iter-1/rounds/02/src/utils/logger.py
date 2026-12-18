"""Operation and system logging.

Logs are appended to <FILE_PATHS['log_dir']>/operation.log and <FILE_PATHS['log_dir']>/system.log.
Each write opens the file in append mode, so the log always reflects the current directory state.
"""
import datetime
import os

from config.settings import FILE_PATHS

OPERATION_LOG_NAME = "operation.log"
SYSTEM_LOG_NAME = "system.log"


def _log_path(filename):
    return os.path.join(FILE_PATHS["log_dir"], filename)


def _append(filename, level, message):
    """Append one line to a log file. Logging must never crash the application."""
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{timestamp} | {level} | {message}\n"
        with open(_log_path(filename), "a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...) in operation.log."""
    _append(OPERATION_LOG_NAME, "INFO",
            f"user={user or 'anonymous'} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, chart generation, ...) in system.log."""
    _append(SYSTEM_LOG_NAME, "INFO", f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition in system.log."""
    _append(SYSTEM_LOG_NAME, "ERROR", f"error in {operation} | {content}")
