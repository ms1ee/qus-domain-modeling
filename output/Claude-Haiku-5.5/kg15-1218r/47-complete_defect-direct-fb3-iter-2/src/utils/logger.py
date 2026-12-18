"""System logging to logs/system.log. Logging never crashes the program."""

import logging
import threading

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_init_lock = threading.Lock()
_initialised = False


def _get_logger():
    global _initialised
    with _init_lock:
        if not _initialised:
            _initialised = True
            try:
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                _logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: the log file cannot be opened ({exc.strerror or exc}). Logging is disabled.")
    return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message.replace("\n", " "))
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | user={user} | op={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
