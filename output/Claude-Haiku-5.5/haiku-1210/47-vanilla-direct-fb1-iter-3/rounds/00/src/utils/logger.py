"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    """Return the configured logger, creating the log file handler on first use."""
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
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (start-up, shutdown, backups, database mode, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
