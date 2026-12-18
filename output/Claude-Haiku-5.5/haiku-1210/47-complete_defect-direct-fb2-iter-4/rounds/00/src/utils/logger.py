"""System logging: operations, system events and errors are written to logs/system.log."""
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
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc}); logging to console instead.")
                logger.addHandler(logging.StreamHandler())
            _logger = logger
        return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or restore."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
