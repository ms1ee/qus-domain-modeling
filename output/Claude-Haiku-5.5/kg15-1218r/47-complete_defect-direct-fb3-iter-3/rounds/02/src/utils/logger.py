"""System logging to logs/system.log. Logging never raises into the caller."""
import logging
import os

from config.settings import LOG_DIR, LOG_FILE

_logger = None


def _get_logger():
    global _logger
    if _logger is None:
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: could not open log file {LOG_FILE}: {exc}")
            logger.addHandler(logging.NullHandler())
        _logger = logger
    return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, CRUD, ...)."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database init, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
