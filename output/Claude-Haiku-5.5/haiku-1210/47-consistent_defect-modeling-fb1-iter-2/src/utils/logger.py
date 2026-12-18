"""Operation and system logging."""
import logging

from config.settings import FILE_PATHS, ensure_directories


def _build_logger(name, path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        ensure_directories()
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
    try:
        _operation_logger.info("user=%s | operation=%s | content=%s", user, operation, content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, backup, ...)."""
    try:
        _system_logger.info("event=%s | content=%s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
