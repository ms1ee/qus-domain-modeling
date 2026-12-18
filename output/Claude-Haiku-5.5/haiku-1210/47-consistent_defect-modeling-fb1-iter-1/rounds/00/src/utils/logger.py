"""Operation and system logging.

Operation records go to logs/operation.log; system events and errors go to logs/system.log.
"""
import logging
import os

from config.settings import FILE_PATHS


def _make_logger(name, filename):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    log_dir = FILE_PATHS["log_dir"]
    path = os.path.join(log_dir, filename)
    try:
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file {path} is unavailable ({exc}).")
        logger.addHandler(logging.NullHandler())
    return logger


_operation_logger = _make_logger("library.operation", "operation.log")
_system_logger = _make_logger("library.system", "system.log")


def current_actor():
    """Return the student ID of the logged-in user, or 'anonymous'."""
    try:
        from services.auth_service import auth_service
        user = auth_service.current_user
        return user["StudentId"] if user else "anonymous"
    except Exception:
        return "anonymous"


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    actor = user if user else current_actor()
    _operation_logger.info("user=%s | operation=%s | %s", actor, operation, content)


def log_system_event(event, content):
    """Record a system-level event."""
    _system_logger.info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _system_logger.error("operation=%s | %s", operation, content)
