"""System logging to logs/system.log. Logging failures never crash the program."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level, text):
    try:
        _get_logger().log(level, text)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines=30):
    """Return the last N log lines, or None if the file cannot be read."""
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (FileNotFoundError, PermissionError, OSError):
        return None
