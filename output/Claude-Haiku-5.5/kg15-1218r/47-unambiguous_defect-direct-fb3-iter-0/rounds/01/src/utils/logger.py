"""System logging to logs/system.log. Logging never raises exceptions to callers."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_logger = None
_logger_lock = threading.Lock()


def _get_logger():
    global _logger
    with _logger_lock:
        if _logger is None:
            logger = logging.getLogger("library_system")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"[Warning] Log file unavailable, logging to console only: {exc}")
                logger.addHandler(logging.StreamHandler())
            _logger = logger
        return _logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
