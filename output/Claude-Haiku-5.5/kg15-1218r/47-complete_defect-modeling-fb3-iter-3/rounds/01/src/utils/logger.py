"""System logging helpers. Records are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger():
    """Create (once) and return the library logger."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: system log file is unavailable ({exc}).")
    _logger = logger
    return logger


def _write(level, text):
    try:
        _get_logger().log(level, text)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OP | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore...)."""
    _write(logging.INFO, f"SYS | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERR | {operation} | {content}")
