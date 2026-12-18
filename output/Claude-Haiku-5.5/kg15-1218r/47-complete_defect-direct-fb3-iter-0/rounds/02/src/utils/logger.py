"""System logging: records key operations, system events and errors to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger():
    """Return the shared file logger, creating it on first use."""
    global _logger
    if _logger is not None:
        return _logger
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


def _write(level, message):
    """Write a message; logging failures must never crash the program."""
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
