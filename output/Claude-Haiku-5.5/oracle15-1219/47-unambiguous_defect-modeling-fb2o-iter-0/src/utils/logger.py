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
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except (OSError, PermissionError) as exc:
            logger.addHandler(logging.NullHandler())
            print(f"Warning: log file unavailable ({exc}); logging is disabled.")
    _logger = logger
    return logger


def _write(level, message):
    """Write a log record. Logging failures must never break the program."""
    try:
        _get_logger().log(level, message)
        return True
    except Exception:
        return False


def log_operation(operation, user, content):
    """Record a user-level key operation."""
    return _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or notification."""
    return _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    return _write(logging.ERROR, f"ERROR | op={operation} | {content}")
