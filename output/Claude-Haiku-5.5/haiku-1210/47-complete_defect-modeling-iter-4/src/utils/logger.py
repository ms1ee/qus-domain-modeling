"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os
import threading

from config import settings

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
                os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc}). Logging to console only.")
                logger.addHandler(logging.StreamHandler())
            _logger = logger
        return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception as exc:  # logging must never crash the program
        print(f"Warning: failed to write log entry ({exc}).")


def _who(user):
    if user is None:
        return "anonymous"
    return str(user)


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OP | {operation} | user={_who(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYS | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERR | {operation} | {content}")
