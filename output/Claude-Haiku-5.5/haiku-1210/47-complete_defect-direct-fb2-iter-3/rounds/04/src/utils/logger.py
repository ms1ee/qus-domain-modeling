"""System logging to logs/system.log."""
import logging
import os

from config.settings import LOG_DIR, LOG_FILE

_LOGGER_NAME = "library_system"
_logger = logging.getLogger(_LOGGER_NAME)


def _setup_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_setup_logger()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:  # noqa: BLE001 - logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, mode switch...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")


def read_recent_log_lines(count=30):
    """Return the last `count` log lines, or None if the file cannot be read."""
    try:
        with open(LOG_FILE, encoding="utf-8") as handle:
            lines = handle.readlines()
        return [line.rstrip("\n") for line in lines[-count:]]
    except FileNotFoundError:
        return None
    except (PermissionError, OSError):
        return None
