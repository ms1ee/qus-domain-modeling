"""Operation and system logging.

Operation records (logins, borrowing, data changes) go to logs/operation.log.
System events and errors go to logs/system.log.
"""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _make_logger(name, filename):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(
            os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: cannot write log file '{filename}': {exc}")
    return logger


_operation_logger = _make_logger("library.operation", "operation.log")
_system_logger = _make_logger("library.system", "system.log")


def _safe_log(func, message):
    try:
        func(message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    message = f"user={user or 'anonymous'} | operation={operation} | {content}"
    _safe_log(_operation_logger.info, message)


def log_system_event(event, content):
    """Record a system-level event."""
    _safe_log(_system_logger.info, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_log(_system_logger.error, f"error in {operation} | {content}")
