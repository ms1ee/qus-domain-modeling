"""Operation and system logging.

Operation events go to logs/operation.log; system events and errors go to logs/system.log.
"""
import logging
import os
import threading

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_lock = threading.Lock()
_loggers = {}


def _get_logger(name, path):
    with _lock:
        if name in _loggers:
            return _loggers[name]
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file unavailable ({path}): {exc}")
        _loggers[name] = logger
        return logger


def _write(name, path, level, message):
    try:
        _get_logger(name, path).log(level, message)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...)."""
    _write("operation", FILE_PATHS["operation_log"], logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
