"""Operation and system logging. Logging never raises exceptions to callers."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _create_logger(name, file_path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        handler = logging.FileHandler(file_path, encoding="utf-8")
    except OSError as exc:
        print(f"Warning: cannot open log file {file_path}: {exc}", file=sys.stderr)
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _create_logger("library.system", FILE_PATHS["system_log"])


def _write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a key business operation (login, borrowing, data modification...).

    Operations are written to logs/operation.log and mirrored to logs/system.log
    so that the system log holds all key operations and exceptions (audit trail).
    """
    message = f"user={user or 'anonymous'} | operation={operation} | {content}"
    _write(_operation_logger, logging.INFO, message)
    _write(_system_logger, logging.INFO, f"operation: {message}")


def log_system_event(event, content):
    """Record a system-level event (start-up, backup, database status...)."""
    _write(_system_logger, logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(_system_logger, logging.ERROR, f"error in {operation} | {content}")
