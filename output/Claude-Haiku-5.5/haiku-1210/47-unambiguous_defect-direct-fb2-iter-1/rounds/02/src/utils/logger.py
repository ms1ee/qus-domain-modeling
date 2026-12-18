"""System logging to logs/system.log."""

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
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        except OSError as exc:
            handler = logging.StreamHandler(sys.stderr)
            handler.setLevel(logging.ERROR)
            print(f"[WARNING] Log file unavailable ({exc}); errors go to the console.", file=sys.stderr)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level, text):
    try:
        getattr(_get_logger(), level)(text)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
