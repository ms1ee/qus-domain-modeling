"""System logging: operations, events and errors are written to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_logger = logging.getLogger(_LOGGER_NAME)


def _setup_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: system log file is unavailable ({exc.strerror or exc}).")


_setup_logger()


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key user operation."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
