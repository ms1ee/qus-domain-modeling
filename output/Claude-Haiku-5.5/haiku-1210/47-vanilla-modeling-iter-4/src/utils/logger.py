"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger() -> logging.Logger:
    """Create (once) and return the shared system logger."""
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    except (OSError, PermissionError) as exc:
        print(f"Warning: the system log file cannot be written ({exc}).")
    _logger = logger
    return logger


def _write(level: int, message: str) -> None:
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content) -> None:
    """Record a user operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event (startup, database initialisation, backup, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
