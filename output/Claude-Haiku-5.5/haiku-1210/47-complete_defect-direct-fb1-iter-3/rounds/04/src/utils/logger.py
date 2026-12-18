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
        if _logger is None:
            logger = logging.getLogger("library_system")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            if not logger.handlers:
                try:
                    os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                    handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                except OSError:
                    handler = logging.NullHandler()
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(handler)
            _logger = logger
        return _logger


def _write(level, text):
    try:
        _get_logger().log(level, text)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OP | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
