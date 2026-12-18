"""Operation and system logging.

Operation records go to logs/operation.log (and are echoed to logs/system.log).
System events and errors go to logs/system.log.
"""
import logging

from config.settings import FILE_PATHS, ensure_directories

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _make_logger(name, file_path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        ensure_directories()
        handler = logging.FileHandler(file_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    return logger


_operation_logger = _make_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _make_logger("library.system", FILE_PATHS["system_log"])


def _safe_write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification, ...)."""
    message = f"operation={operation} | user={user or 'anonymous'} | content={content}"
    _safe_write(_operation_logger, logging.INFO, message)
    _safe_write(_system_logger, logging.INFO, "OPERATION " + message)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, initialization, ...)."""
    _safe_write(_system_logger, logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _safe_write(_system_logger, logging.ERROR, f"error_in={operation} | {content}")
