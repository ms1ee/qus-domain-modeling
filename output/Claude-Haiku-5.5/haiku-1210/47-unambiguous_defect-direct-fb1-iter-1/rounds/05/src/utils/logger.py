"""System logging to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_init_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    with _init_lock:
        if _logger is None:
            logger = logging.getLogger(_LOGGER_NAME)
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file is unavailable ({exc}).")
            _logger = logger
    return _logger


def _clean(content):
    return str(content).replace("\r", " ").replace("\n", " ")


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write("info", f"OPERATION | {operation} | user={_clean(user)} | {_clean(content)}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backups, ...)."""
    _write("info", f"SYSTEM | {_clean(event)} | {_clean(content)}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {_clean(operation)} | {_clean(content)}")
