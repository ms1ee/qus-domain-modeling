"""System logging to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS, ensure_directories

LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            ensure_directories()
            handler = logging.FileHandler(
                os.path.join(FILE_PATHS["log_dir"], "system.log"), encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    _logger = logger
    return _logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key user operation."""
    _write("info", f"OPERATION | {operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
