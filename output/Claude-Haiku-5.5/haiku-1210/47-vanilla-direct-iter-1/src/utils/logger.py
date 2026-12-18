"""Application logging. Operations, system events and errors are written to logs/system.log."""
import logging
import os
import sys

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
    except OSError as exc:
        sys.stderr.write(f"Warning: cannot open log file ({exc}). Logging to console.\n")
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | user={user or 'anonymous'} | action={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | action={operation} | {content}")
