"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_logger():
    if _logger.handlers:
        return
    handler = None
    try:
        log_file = FILE_PATHS["log_file"]
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        handler = logging.FileHandler(log_file, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


def _safe_log(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        pass


_setup_logger()


def log_operation(operation, user, content):
    """Record a key business operation."""
    _safe_log(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _safe_log(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_log(logging.ERROR, f"ERROR | op={operation} | {content}")
