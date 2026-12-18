"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS, ensure_directories

LOG_FILE_PATH = os.path.join(FILE_PATHS["log_dir"], "system.log")
_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_logger():
    if _logger.handlers:
        return
    ensure_directories()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        handler = logging.FileHandler(LOG_FILE_PATH, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.WARNING)
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


_setup_logger()


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
