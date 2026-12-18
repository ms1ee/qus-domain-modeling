"""System logging to logs/system.log."""
import logging
import sys

from config.settings import FILE_PATHS

_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        import os
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable: {exc}", file=sys.stderr)
    _logger = logger
    return logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception as exc:  # logging must never crash the application
        print(f"Logging failure: {exc}", file=sys.stderr)


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, initialisation...)."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("error", f"ERROR | {operation} | {content}")
