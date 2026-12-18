"""Logging and audit trail. Records are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    _logger = logger
    return logger


def _write(level, text):
    try:
        _get_logger().log(level, text)
    except Exception:
        # Logging must never break the application.
        pass


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | operation={operation} | {content}")
