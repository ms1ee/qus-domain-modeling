"""Operation and system logging. Files: logs/operation.log and logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS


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


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info("%s | user=%s | %s", operation, user or "anonymous", content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event such as startup, backup or database initialization."""
    try:
        _system_logger.info("%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error("%s | %s", operation, content)
    except Exception:
        pass
