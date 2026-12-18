"""System logging: records key operations, errors and events in logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger(_LOGGER_NAME)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"[Warning] Log file unavailable ({exc}); logging to console only.")
                logger.addHandler(logging.StreamHandler())
        _logger = logger
        return _logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception as exc:  # logging must never crash the program
        print(f"[Warning] Logging failed: {exc}")


def log_operation(operation, user, content):
    """Record a user-visible business operation."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, shutdown or backup."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
