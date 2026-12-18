"""Operation and system logging.

- logs/operation.log : key business operations (login, borrow, data changes ...)
- logs/system.log    : system events and errors (also receives operations)
"""
import logging
import os

from config import settings

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter(LOG_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: logging to {path} is unavailable: {exc}")
    return logger


_operation_logger = _build_logger("library.operation", settings.FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", settings.FILE_PATHS["system_log"])


def _write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a key business operation with the acting user."""
    message = f"OPERATION={operation} | USER={user or 'anonymous'} | CONTENT={content}"
    _write(_operation_logger, logging.INFO, message)
    _write(_system_logger, logging.INFO, message)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, initialization ...)."""
    _write(_system_logger, logging.INFO, f"EVENT={event} | CONTENT={content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(_system_logger, logging.ERROR, f"ERROR | OPERATION={operation} | {content}")
