"""System logging to logs/system.log. Logging never raises exceptions to callers."""
import logging
import os

from config.settings import FILE_PATHS, ensure_directories

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            ensure_directories()
            handler = logging.FileHandler(
                os.path.join(FILE_PATHS["log_dir"], "system.log"), encoding="utf-8"
            )
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _actor_name(user):
    if user is None:
        return "guest"
    if hasattr(user, "student_id"):
        return str(user.student_id)
    return str(user)


def _safe_log(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _safe_log(logging.INFO, f"OPERATION | {operation} | user={_actor_name(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _safe_log(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_log(logging.ERROR, f"ERROR | {operation} | {content}")
