"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_logger = None


def _get_logger():
    """Return the shared logger, creating its file handler on first use."""
    global _logger
    with _lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger(_LOGGER_NAME)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            except OSError:
                handler = logging.StreamHandler()
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        _logger = logger
        return _logger


def _write(level, message):
    """Write a message; logging problems must never crash the program."""
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backups, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines=20):
    """Return the last lines of the log file, or None if it cannot be read."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (FileNotFoundError, PermissionError, OSError):
        return None
