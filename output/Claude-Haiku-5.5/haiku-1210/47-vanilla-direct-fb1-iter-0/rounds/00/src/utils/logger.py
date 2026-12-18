"""System logging to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

LOG_FILE = os.path.join(FILE_PATHS["log_dir"], "system.log")
_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


_setup_handler()


def _safe_log(level, message):
    try:
        _logger.log(level, message)
    except Exception:  # logging must never break the application
        pass


def log_operation(operation, user, content):
    """Record a key business operation with its actor."""
    actor = user if user else "anonymous"
    _safe_log(logging.INFO, f"OPERATION | {operation} | user={actor} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backups...)."""
    _safe_log(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_log(logging.ERROR, f"ERROR | {operation} | {content}")
