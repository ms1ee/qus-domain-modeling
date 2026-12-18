"""System logging: records key operations, events and errors to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"

_logger = None
_logger_lock = threading.Lock()


def _get_logger():
    """Create (once) and return the application logger."""
    global _logger
    with _logger_lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(
                os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME), encoding="utf-8"
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file is unavailable ({exc}). Logging to console only.")
            console = logging.StreamHandler()
            console.setFormatter(formatter)
            logger.addHandler(console)
        _logger = logger
        return _logger


def _write(level, message):
    """Write a record; logging failures must never crash the program."""
    try:
        _get_logger().log(level, message)
    except Exception:  # noqa: BLE001 - logging must be non-fatal
        pass


def log_operation(operation, user, content):
    """Record a user-level business operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
