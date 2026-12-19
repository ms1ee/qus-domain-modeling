"""System logging. Key operations and exceptions are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_initialized = False


def _init_logger():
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
        print(f"Warning: file logging is disabled: {exc}")


def _write(level, message):
    _init_logger()
    try:
        _logger.log(level, message)
    except Exception:
        # Logging must never break the program.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
