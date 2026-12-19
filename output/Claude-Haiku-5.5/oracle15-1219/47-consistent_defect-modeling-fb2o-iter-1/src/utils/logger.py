"""Operation and system logging.

Key operations are written to logs/operation.log and also to logs/system.log,
which records all key operations and exceptions (PRD sections 2.5 and 3.4).
"""
import logging
import os
import threading

from config.settings import FILE_PATHS

_state_lock = threading.Lock()
_current_operator = "anonymous"


def _build_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def set_current_operator(user_id):
    """Record which user is currently operating the system (None resets it)."""
    global _current_operator
    with _state_lock:
        _current_operator = user_id or "anonymous"


def get_current_operator():
    """Return the identifier of the user currently operating the system."""
    with _state_lock:
        return _current_operator


def log_operation(operation, user, content):
    """Log a business operation (login, borrow, data modification, ...).

    The record is written to logs/operation.log and logs/system.log.
    """
    actor = user or get_current_operator()
    message = "op=%s | user=%s | %s"
    _operation_logger.info(message, operation, actor, content)
    _system_logger.info(message, operation, actor, content)


def log_system_event(event, content):
    """Log a system-level event (startup, backup, database status, ...)."""
    _system_logger.info("event=%s | %s", event, content)


def log_error(operation, content):
    """Log an exception or error condition."""
    _system_logger.error("error in %s | %s", operation, content)
