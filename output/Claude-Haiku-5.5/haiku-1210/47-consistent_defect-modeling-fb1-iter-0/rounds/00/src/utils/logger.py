"""File loggers for operation auditing and system/error events."""
import logging
import os

from config.settings import FILE_PATHS


def _make_logger(name, path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({path}): {exc}")
    return logger


_operation_logger = _make_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _make_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a user operation (login, borrow, data modification, ...)."""
    _operation_logger.info("user=%s | operation=%s | %s", user or "anonymous", operation, content)


def log_system_event(event, content):
    """Record a system event (startup, backup, database mode, ...)."""
    _system_logger.info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or failed operation."""
    _system_logger.error("operation=%s | ERROR | %s", operation, content)
