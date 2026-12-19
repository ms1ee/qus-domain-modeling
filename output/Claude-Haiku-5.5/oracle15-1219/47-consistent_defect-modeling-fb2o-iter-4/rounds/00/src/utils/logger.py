"""Logging helpers writing to logs/operation.log and logs/system.log."""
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
        except OSError as exc:
            print(f"Warning: log file unavailable ({path}): {exc}")
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification...)."""
    try:
        _operation_logger.info(f"{operation} | user={user or 'anonymous'} | {content}")
    except Exception:  # logging must never break the application
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, database status, backups...)."""
    try:
        _system_logger.info(f"{event} | {content}")
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error(f"{operation} | {content}")
    except Exception:
        pass
