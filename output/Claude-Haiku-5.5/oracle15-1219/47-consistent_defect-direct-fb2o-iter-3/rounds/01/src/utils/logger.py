"""Operation and system logging.

Operation records (login, borrowing, data modification, ...) are written to
logs/operation.log and also to logs/system.log. Exceptions and system events
are written to logs/system.log.
"""
import logging
import os
import threading

from config.settings import LOG_DIR

_LOCK = threading.Lock()
_loggers = {}


def _sanitize(text) -> str:
    return str(text).replace("\r", " ").replace("\n", " ")


def _get_logger(name: str, filename: str):
    with _LOCK:
        if name in _loggers:
            return _loggers[name]
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(LOG_DIR, exist_ok=True)
                handler = logging.FileHandler(os.path.join(LOG_DIR, filename), encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: cannot write log file '{filename}': {exc}")
        _loggers[name] = logger
        return logger


def log_operation(operation, user, content):
    """Record a business operation with its time, user and content."""
    message = f"user={_sanitize(user)} | operation={_sanitize(operation)} | {_sanitize(content)}"
    try:
        _get_logger("operation", "operation.log").info(message)
    except Exception:
        pass
    try:
        _get_logger("system", "system.log").info(f"operation | {message}")
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event (startup, backup, database initialisation) in system.log."""
    try:
        _get_logger("system", "system.log").info(f"event={_sanitize(event)} | {_sanitize(content)}")
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition in system.log."""
    try:
        _get_logger("system", "system.log").error(
            f"error_in={_sanitize(operation)} | {_sanitize(content)}"
        )
    except Exception:
        pass
