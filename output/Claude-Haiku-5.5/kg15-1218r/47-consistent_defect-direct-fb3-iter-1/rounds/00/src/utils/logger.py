"""Operation and system logging to logs/operation.log and logs/system.log."""
import logging

from config.settings import FILE_PATHS, ensure_directories


def _build_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        ensure_directories()
        try:
            handler = logging.FileHandler(path, encoding="utf-8")
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification, ...)."""
    _operation_logger.info(f"user={user} | operation={operation} | content={content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, schema checks, ...)."""
    _system_logger.info(f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _system_logger.error(f"error in {operation} | {content}")
