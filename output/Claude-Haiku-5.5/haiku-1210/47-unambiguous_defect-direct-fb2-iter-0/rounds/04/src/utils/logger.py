"""Logging utilities writing key operations and errors to logs/system.log."""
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
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _label(user):
    if user is None or user == "":
        return "anonymous"
    if isinstance(user, dict):
        return str(user.get("StudentId", "unknown"))
    return str(user)


def _clean(text):
    return str(text).replace("\n", " ").replace("\r", " ")


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    try:
        _logger.info("OPERATION | %s | user=%s | %s", operation, _label(user), _clean(content))
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    try:
        _logger.info("SYSTEM | %s | %s", event, _clean(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception."""
    try:
        _logger.error("ERROR | %s | %s", operation, _clean(content))
    except Exception:
        pass
