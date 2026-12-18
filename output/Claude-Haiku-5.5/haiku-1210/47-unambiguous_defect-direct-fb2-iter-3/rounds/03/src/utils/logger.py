"""Operation, event and error logging written to logs/system.log."""
import logging
import os
import sys

from config import settings

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    """Return the shared logger, creating the file handler on first use."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            log_dir = settings.FILE_PATHS["log_dir"]
            os.makedirs(log_dir, exist_ok=True)
            handler = logging.FileHandler(os.path.join(log_dir, "system.log"), encoding="utf-8")
        except OSError:
            handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _safe_write(level, message):
    """Write a log record; logging problems must never crash the program."""
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _safe_write("info", f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, schema changes...)."""
    _safe_write("info", f"EVENT | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_write("error", f"ERROR | op={operation} | {content}")
