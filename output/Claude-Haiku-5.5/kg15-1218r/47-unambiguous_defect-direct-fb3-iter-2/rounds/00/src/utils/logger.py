"""Operation, event and error logging written to logs/system.log."""
import logging
import os

from config import settings

_LOGGER_NAME = "library_system"
_logger = logging.getLogger(_LOGGER_NAME)


def _configure_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | action={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or database initialisation."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | operation={operation} | {content}")


_configure_logger()
