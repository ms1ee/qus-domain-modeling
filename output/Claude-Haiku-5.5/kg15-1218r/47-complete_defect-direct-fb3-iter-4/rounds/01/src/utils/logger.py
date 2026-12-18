"""System logging: key operations, system events, and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"


def _build_logger():
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(
            os.path.join(FILE_PATHS["log_dir"], "system.log"), encoding="utf-8"
        )
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _logger.info("OPERATION | op=%s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, mode changes, ...)."""
    _logger.info("SYSTEM | event=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _logger.error("ERROR | op=%s | %s", operation, content)
