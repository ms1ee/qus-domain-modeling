"""Operation and system logging.

Each write opens the log file in append mode, so the log file is always
(re)created and reflects every entry, even if it was removed while the
program was running.
"""
import os
import threading
from datetime import datetime

from config import settings

_lock = threading.Lock()

OPERATION_NAMES = {
    "LOGIN": "user login",
    "LOGIN_FAILED": "user login failed",
    "LOGOUT": "user logout",
    "REGISTER": "user registration",
    "BORROW": "book borrowing",
    "BORROW_FAILED": "book borrowing failed",
    "RETURN": "book return",
    "RESERVE": "book reservation",
    "ADD_BOOK": "data modification (add book)",
    "UPDATE_BOOK": "data modification (update book)",
    "DELETE_BOOK": "data modification (delete book)",
    "UPDATE_USER": "data modification (update user)",
    "DELETE_USER": "data modification (delete user)",
    "SET_PERMISSION": "data modification (permission)",
}


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def _append(path, line):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with _lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return True
    except OSError as exc:
        print(f"Warning: could not write to log file {path} ({exc}).")
        return False


def _timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log_operation(operation, user, content):
    """Record a key business operation: operation time, user, operation and content."""
    op_text = str(operation)
    description = OPERATION_NAMES.get(op_text, op_text.lower().replace("_", " "))
    line = (
        f"{_timestamp()} | INFO | user={_clean(user if user is not None else 'anonymous')} | "
        f"operation={_clean(op_text)} ({_clean(description)}) | content={_clean(content)}"
    )
    _append(settings.OPERATION_LOG_FILE, line)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    line = f"{_timestamp()} | INFO | event={_clean(event)} | {_clean(content)}"
    _append(settings.SYSTEM_LOG_FILE, line)


def log_error(operation, content):
    """Record an exception or error condition."""
    line = f"{_timestamp()} | ERROR | error in {_clean(operation)} | {_clean(content)}"
    _append(settings.SYSTEM_LOG_FILE, line)
