"""Operation and system logging.

Key operations are written to logs/operation.log and mirrored to logs/system.log
(Section 3.4 requires key operations and exceptions to be recorded in system.log).
"""
import logging
import os
import sys

from config.settings import LOG_DIR

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name, filename):
    """Create a file-backed logger; falls back to a null handler if the file is unavailable."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(os.path.join(LOG_DIR, filename), encoding="utf-8")
    except OSError as exc:
        print(f"[WARNING] Log file unavailable ({filename}): {exc}", file=sys.stderr)
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", "operation.log")
_system_logger = _build_logger("library.system", "system.log")


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...).

    The entry is written to operation.log and also to system.log.
    """
    message = "user=%s | operation=%s | content=%s"
    try:
        _operation_logger.info(message, user, operation, content)
    except Exception:  # logging must never break the business flow
        pass
    try:
        _system_logger.info("operation=" + message, user, operation, content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, backup, chart generation, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception."""
    try:
        _system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
