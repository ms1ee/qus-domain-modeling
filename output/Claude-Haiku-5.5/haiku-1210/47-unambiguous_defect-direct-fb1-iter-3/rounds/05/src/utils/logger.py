"""Logging and audit trail for the library management system."""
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
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            sys.stderr.write(f"Warning: log file unavailable ({exc}).\n")
    _logger = logger
    return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user if user else '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, shutdown...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
