"""Logging of key operations, system events and errors to logs/system.log."""
import logging
import os

from config import settings

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _configure() -> None:
    if _logger.handlers:
        return
    try:
        os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_configure()


def log_operation(operation, user, content):
    """Record a user-level business operation."""
    _logger.info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _logger.info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _logger.error("ERROR | %s | %s", operation, content)
