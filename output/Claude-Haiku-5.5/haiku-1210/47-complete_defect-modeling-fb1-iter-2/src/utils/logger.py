"""System logging and auditing."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        _logger.addHandler(handler)
    except OSError:
        _logger.addHandler(logging.NullHandler())


_setup_handler()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation for auditing."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
