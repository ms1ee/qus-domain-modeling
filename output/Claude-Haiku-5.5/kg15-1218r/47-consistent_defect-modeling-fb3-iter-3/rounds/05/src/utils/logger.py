"""Operation and system logging.

Operation events (login, borrowing, data modification) are written to
logs/operation.log and also to logs/system.log so the audit trail is complete.
System events and errors are written to logs/system.log.
"""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
_LOGGERS = {}  # key -> absolute path the logger currently writes to
_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _get_logger(key, path):
    """Return the logger for key, (re)attaching a file handler when the path changes."""
    with _LOCK:
        logger = logging.getLogger(f"library_system.{key}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        abspath = os.path.abspath(path)
        if _LOGGERS.get(key) != abspath:
            for handler in list(logger.handlers):
                logger.removeHandler(handler)
                try:
                    handler.close()
                except OSError:
                    pass
            try:
                os.makedirs(os.path.dirname(abspath), exist_ok=True)
                handler = logging.FileHandler(abspath, encoding="utf-8")
                handler.setFormatter(logging.Formatter(_FORMAT))
                logger.addHandler(handler)
            except OSError:
                logger.addHandler(logging.NullHandler())
            _LOGGERS[key] = abspath
        return logger


def _write(key, path, level, message):
    try:
        _get_logger(key, path).log(level, message)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user (operation.log and system.log)."""
    message = f"user={user or 'anonymous'} | operation={operation} | {content}"
    _write("operation", FILE_PATHS["operation_log"], logging.INFO, message)
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"audit | {message}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
