"""Operation and system logging.

operation.log -> user operations (login, borrow, data modification, ...)
system.log    -> system events, backups, and errors
"""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_LOGGERS = {}


def _get_logger(name, filename):
    if name in _LOGGERS:
        return _LOGGERS[name]
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    _LOGGERS[name] = logger
    return logger


def log_operation(operation, user, content):
    """Record a user operation in logs/operation.log."""
    _get_logger("library.operation", "operation.log").info(
        "user=%s | operation=%s | %s", user, operation, content
    )


def log_system_event(event, content):
    """Record a system event in logs/system.log."""
    _get_logger("library.system", "system.log").info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception in logs/system.log."""
    _get_logger("library.system", "system.log").error("operation=%s | %s", operation, content)
