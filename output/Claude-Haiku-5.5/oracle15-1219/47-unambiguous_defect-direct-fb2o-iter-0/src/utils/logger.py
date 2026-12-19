"""System logging to logs/system.log."""
import logging
from logging.handlers import RotatingFileHandler

from config.settings import FILE_PATHS, ensure_directories

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    try:
        ensure_directories()
        handler = RotatingFileHandler(
            FILE_PATHS["log_file"], maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: file logging is unavailable ({exc}).")


_setup_handler()


def log_operation(operation, user, content):
    """Record a user-level business operation."""
    _logger.info("OPERATION | operation=%s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _logger.info("SYSTEM | event=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _logger.error("ERROR | operation=%s | %s", operation, content)
