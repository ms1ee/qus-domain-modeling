"""Operation and system logging.

Operation records go to <log_dir>/operation.log and system/error records to
<log_dir>/system.log. The log directory is resolved on every write from
FILE_PATHS["log_dir"], so the destination follows the current configuration.
"""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _get_logger(name, filename):
    path = os.path.join(FILE_PATHS["log_dir"], filename)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if getattr(logger, "_library_path", None) == path and logger.handlers:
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
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    logger._library_path = path
    return logger


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        logger = _get_logger("library.operation", "operation.log")
        logger.info("%s | user=%s | %s", operation, user or "anonymous", content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event such as startup, backup or database initialization."""
    try:
        logger = _get_logger("library.system", "system.log")
        logger.info("%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition in system.log."""
    try:
        logger = _get_logger("library.system", "system.log")
        logger.error("%s | %s", operation, content)
    except Exception:
        pass
