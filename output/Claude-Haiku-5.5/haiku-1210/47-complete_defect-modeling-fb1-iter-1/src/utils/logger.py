"""System logging: operations, system events and errors go to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _build_logger():
    os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    return logger


def _get_logger():
    global _logger
    if _logger is None:
        _logger = _build_logger()
    return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        pass  # logging must never break the application


try:
    # Create logs/ and logs/system.log as soon as the module is imported.
    _get_logger()
except Exception:
    pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as start-up or backup."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
