"""System logging: operations, system events and errors are written to logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger() -> logging.Logger:
    """Create (once) and return the application logger."""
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
            handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _write(level: int, message: str) -> None:
    """Write a log record; logging problems must never crash the program."""
    try:
        _get_logger().log(level, message)
    except Exception:
        pass


def _actor(user) -> str:
    """Return a printable identifier for the acting user."""
    if user is None or user == "":
        return "system"
    return str(getattr(user, "student_id", user))


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={_actor(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, shutdown or backup."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
