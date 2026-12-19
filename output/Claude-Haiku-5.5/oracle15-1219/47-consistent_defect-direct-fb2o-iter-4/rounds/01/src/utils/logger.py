"""Operation and system logging."""
import logging
import os

from config.settings import LOG_DIR, OPERATION_LOG_FILE, SYSTEM_LOG_FILE

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_loggers = {}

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


def _get_logger(name, path):
    """Return a configured logger that writes to the given file."""
    if name in _loggers:
        return _loggers[name]
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
        except OSError as exc:
            print(f"Warning: logging to {path} is unavailable ({exc}).")
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
    _loggers[name] = logger
    return logger


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(operation, user, content):
    """Record a key business operation with operation time, user, operation and content."""
    op_text = str(operation)
    description = OPERATION_NAMES.get(op_text, op_text.lower().replace("_", " "))
    _get_logger("operation", OPERATION_LOG_FILE).info(
        "time_user=%s | operation=%s (%s) | content=%s",
        _clean(user if user is not None else "anonymous"),
        _clean(op_text),
        _clean(description),
        _clean(content),
    )


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    _get_logger("system", SYSTEM_LOG_FILE).info("event=%s | %s", _clean(event), _clean(content))


def log_error(operation, content):
    """Record an exception or error condition."""
    _get_logger("system", SYSTEM_LOG_FILE).error("error in %s | %s", _clean(operation), _clean(content))
