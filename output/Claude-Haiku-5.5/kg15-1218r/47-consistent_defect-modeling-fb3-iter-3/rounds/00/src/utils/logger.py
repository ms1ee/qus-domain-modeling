"""Operation and system logging.

Operation events (login, borrowing, data modification) go to logs/operation.log.
System events and errors go to logs/system.log.
"""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
_LOGGERS = {}
_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _get_logger(key, path):
    with _LOCK:
        cached = _LOGGERS.get(key)
        if cached is not None:
            return cached
        logger = logging.getLogger(f"library_system.{key}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                handler = logging.FileHandler(path, encoding="utf-8")
                handler.setFormatter(logging.Formatter(_FORMAT))
                logger.addHandler(handler)
            except OSError:
                logger.addHandler(logging.NullHandler())
        _LOGGERS[key] = logger
        return logger


def _write(key, path, level, message):
    try:
        _get_logger(key, path).log(level, message)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(
        "operation",
        FILE_PATHS["operation_log"],
        logging.INFO,
        f"user={user or 'anonymous'} | operation={operation} | {content}",
    )


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
