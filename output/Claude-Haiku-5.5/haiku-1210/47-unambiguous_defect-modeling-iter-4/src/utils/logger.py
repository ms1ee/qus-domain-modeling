"""System logging to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: the log file cannot be opened ({exc}). Logging to console only.")
            logger.addHandler(logging.StreamHandler())
        _logger = logger
    return _logger


def _write(level: str, message: str) -> None:
    try:
        getattr(_get_logger(), level)(message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content) -> None:
    """Record a key business operation."""
    _write("info", f"OPERATION | op={operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event."""
    _write("info", f"SYSTEM | event={event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write("error", f"ERROR | op={operation} | {content}")
