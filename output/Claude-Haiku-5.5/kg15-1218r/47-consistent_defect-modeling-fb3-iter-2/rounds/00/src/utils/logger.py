"""Operation and system logging (logs/operation.log and logs/system.log)."""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
_LOGGERS = {}


def _get_logger(key: str, path: str) -> logging.Logger:
    with _LOCK:
        if key in _LOGGERS:
            return _LOGGERS[key]
        logger = logging.getLogger(f"library.{key}")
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
        _LOGGERS[key] = logger
        return logger


def _write(key: str, path: str, level: int, text: str) -> None:
    try:
        _get_logger(key, path).log(level, text)
    except Exception:  # Logging must never crash the application.
        pass


def log_operation(operation: str, user: str, content: str) -> None:
    """Record a business operation (login, borrow, data modification, ...)."""
    _write("operation", FILE_PATHS["operation_log"], logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, database initialisation, ...)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an exception or error condition."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR,
           f"operation={operation} | error={content}")
