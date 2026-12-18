"""System logging to logs/system.log."""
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
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(handler)
            except OSError:
                pass  # logging must never crash the program
            _logger = logger
        return _logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:  # noqa: BLE001
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write("info", f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write("info", f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("error", f"ERROR | op={operation} | {content}")
