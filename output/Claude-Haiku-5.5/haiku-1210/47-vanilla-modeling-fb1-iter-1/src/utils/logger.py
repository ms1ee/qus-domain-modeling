"""System logging to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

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
        if not logger.handlers:
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc}); logging disabled.")
                logger.addHandler(logging.NullHandler())
        _logger = logger
        return logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write("info", f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, ...)."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
