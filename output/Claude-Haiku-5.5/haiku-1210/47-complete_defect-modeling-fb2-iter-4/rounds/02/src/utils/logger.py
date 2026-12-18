"""Logging utilities writing to logs/system.log."""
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
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _user_label(user):
    if user is None:
        return "anonymous"
    if isinstance(user, dict):
        return str(user.get("StudentId", "anonymous"))
    return str(user)


def log_operation(operation, user, content):
    """Record a key business operation."""
    _get_logger().info("OPERATION | %s | user=%s | %s", operation, _user_label(user), content)


def log_system_event(event, content):
    """Record a system-level event."""
    _get_logger().info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _get_logger().error("ERROR | %s | %s", operation, content)
