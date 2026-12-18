"""System logging to logs/system.log."""
import logging
import os

from config import settings

_logger = None


def _get_logger():
    """Create (once) and return the application logger."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(logging.NullHandler())
    try:
        os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({exc}). Logging to file is disabled.")
    _logger = logger
    return _logger


def _write(level, message):
    """Write a message without ever raising to the caller."""
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
