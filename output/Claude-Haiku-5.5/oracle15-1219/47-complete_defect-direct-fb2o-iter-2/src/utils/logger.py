"""System logging: records key operations, errors and events to logs/system.log."""
import logging
import os
import threading

from config.settings import LOG_DIR, LOG_FILE

_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file unavailable ({exc}). Operations will not be logged to file.")
        _logger = logger
        return logger


def _write(level, message):
    try:
        logger = _get_logger()
        if logger.handlers:
            logger.log(level, message)
    except Exception:
        # Logging must never break the application.
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
