"""System logging and auditing to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_initialized = False


def _init_logger():
    """Attach the file handler once. Falls back silently if the file is unavailable."""
    global _initialized
    if _initialized:
        return
    _initialized = True
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({exc}). Logging to memory only.")
        _logger.addHandler(logging.NullHandler())


def _write(level, message):
    _init_logger()
    try:
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, shutdown or backups."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
