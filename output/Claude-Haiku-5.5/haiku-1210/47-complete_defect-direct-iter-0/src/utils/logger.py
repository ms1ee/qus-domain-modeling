"""System logging. Key operations, exceptions and system events go to logs/system.log."""
import logging
import os

from config import settings

_LOGGER_NAME = "library_system"
_logger = logging.getLogger(_LOGGER_NAME)


def _configure():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    log_dir = settings.FILE_PATHS["log_dir"]
    try:
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(os.path.join(log_dir, "system.log"), encoding="utf-8")
    except OSError as exc:
        print(f"Warning: file logging is unavailable ({exc}).")
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_configure()


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _logger.info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode...)."""
    _logger.info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _logger.error("ERROR | %s | %s", operation, content)
