"""Operation and system logging. Logs are written to logs/operation.log and logs/system.log."""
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
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _operation_logger.info("user=%s | operation=%s | content=%s", user or "anonymous", operation, content)
    _system_logger.info("operation=%s | user=%s | content=%s", operation, user or "anonymous", content)


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backups, ...)."""
    _system_logger.info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _system_logger.error("operation=%s | error=%s", operation, content)
