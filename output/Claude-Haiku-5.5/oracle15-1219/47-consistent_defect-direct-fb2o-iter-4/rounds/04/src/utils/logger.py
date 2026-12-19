"""Operation and system logging.

Operation entries are written to logs/operation.log and mirrored to
logs/system.log so that all key operations and exceptions are audited.
Each write opens the log file in append mode, so the files always reflect
every entry, even if they were removed while the program was running.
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


def _ensure_log_files():
    """Make sure the log files exist as soon as the logger is loaded."""
    for path in (settings.OPERATION_LOG_FILE, settings.SYSTEM_LOG_FILE):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with _lock:
                with open(path, "a", encoding="utf-8"):
                    pass
        except OSError as exc:
            print(f"Warning: could not create log file {path} ({exc}).")


def log_operation(operation, user, content):
    """Record a key business operation: operation time, user, operation and content."""
    op_text = str(operation)
    description = OPERATION_NAMES.get(op_text, op_text.lower().replace("_", " "))
    user_text = _clean(user if user is not None else "anonymous")
    line = (
        f"{_timestamp()} | INFO | user={user_text} | "
        f"operation={_clean(op_text)} ({_clean(description)}) | content={_clean(content)}"
    )
    _append(settings.OPERATION_LOG_FILE, line)
    _append(settings.SYSTEM_LOG_FILE, line)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    line = f"{_timestamp()} | INFO | event={_clean(event)} | {_clean(content)}"
    _append(settings.SYSTEM_LOG_FILE, line)


def log_error(operation, content):
    """Record an exception or error condition."""
    line = f"{_timestamp()} | ERROR | error in {_clean(operation)} | {_clean(content)}"
    _append(settings.SYSTEM_LOG_FILE, line)


_ensure_log_files()
