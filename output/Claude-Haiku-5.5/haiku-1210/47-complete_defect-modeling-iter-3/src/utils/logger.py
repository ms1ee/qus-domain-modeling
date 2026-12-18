"""System logging: key operations, errors and system events go to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"
_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger("library_system")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(
            os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME), encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"[Logger] Warning: cannot write log file ({exc}). Logging to console only.")
        logger.addHandler(logging.StreamHandler())
    _logger = logger
    return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
