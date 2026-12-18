"""Logging utilities that write to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    """Create (once) and return the file logger."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable: {exc}")
    _logger = logger
    return logger


def _write(level, message):
    """Write a message without ever raising to the caller."""
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or initialization."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines=50):
    """Return the last `lines` log lines, or None if the log cannot be read."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            content = handle.readlines()
    except FileNotFoundError:
        return None
    except PermissionError:
        log_error("READ_LOG", "Permission denied reading log file")
        return None
    except OSError as exc:
        log_error("READ_LOG", str(exc))
        return None
    return content[-lines:]
