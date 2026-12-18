"""Logging helpers that record key operations and errors to logs/system.log."""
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
        except OSError:
            handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return _logger


def _write(level, tag, text):
    try:
        _get_logger().log(level, "%s | %s", tag, text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OP={operation} USER={user}", content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode...)."""
    _write(logging.INFO, f"EVENT={event}", content)


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR={operation}", content)
