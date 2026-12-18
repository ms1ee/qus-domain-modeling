"""System logging to logs/system.log. Logging never raises into the caller."""
import logging
import os
import sys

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
            log_dir = FILE_PATHS["log_dir"]
            os.makedirs(log_dir, exist_ok=True)
            handler = logging.FileHandler(os.path.join(log_dir, "system.log"), encoding="utf-8")
        except OSError:
            handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
