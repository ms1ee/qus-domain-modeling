"""System logging to logs/system.log."""

import logging
import sys
import threading

from config.settings import FILE_PATHS

_logger = None
_logger_lock = threading.Lock()


def _get_logger():
    global _logger
    with _logger_lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            import os
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        except OSError as exc:
            handler = logging.StreamHandler(sys.stderr)
            handler.setLevel(logging.WARNING)
            print(f"Warning: cannot open log file ({exc}); logging to console.", file=sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        _logger = logger
        return _logger


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...)."""
    _get_logger().info("OPERATION | op=%s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database events, ...)."""
    _get_logger().info("SYSTEM | event=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _get_logger().error("ERROR | op=%s | %s", operation, content)
