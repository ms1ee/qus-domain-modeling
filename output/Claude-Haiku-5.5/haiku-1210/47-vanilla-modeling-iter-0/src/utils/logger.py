"""System logging: operations, system events and errors are written to logs/system.log."""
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
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"[Warning] Log file unavailable: {exc}")
    _logger = logger
    return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
        return True
    except Exception:
        return False


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification...)."""
    return _write(logging.INFO, f"[OPERATION] op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, database mode, backups...)."""
    return _write(logging.INFO, f"[SYSTEM] event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    return _write(logging.ERROR, f"[ERROR] op={operation} | {content}")
