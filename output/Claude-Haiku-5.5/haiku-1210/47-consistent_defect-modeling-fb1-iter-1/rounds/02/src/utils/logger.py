"""Operation and system logging.

Operation records go to <log_dir>/operation.log; system events and errors go to <log_dir>/system.log.
The log directory is read from FILE_PATHS at call time, so changing FILE_PATHS["log_dir"] takes effect.
"""
import logging
import os

from config.settings import FILE_PATHS


def _get_logger(name, filename):
    """Return a logger whose file handler points at the current log directory."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    path = os.path.abspath(os.path.join(FILE_PATHS["log_dir"], filename))
    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler) and os.path.abspath(handler.baseFilename) == path:
            return logger
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file {path} is unavailable ({exc}).")
        logger.addHandler(logging.NullHandler())
    return logger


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
    _get_logger("library.operation", "operation.log").info(
        "user=%s | operation=%s | %s", actor, operation, content)


def log_system_event(event, content):
    """Record a system-level event."""
    _get_logger("library.system", "system.log").info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _get_logger("library.system", "system.log").error("operation=%s | %s", operation, content)
