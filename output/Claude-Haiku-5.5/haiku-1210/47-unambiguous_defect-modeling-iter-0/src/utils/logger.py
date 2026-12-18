"""System logging to logs/system.log with graceful fallback."""
import logging
import os

from config.settings import FILE_PATHS, LOG_FILE_NAME, ensure_directories

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger():
    global _logger
    if _logger is None:
        logger = logging.getLogger(_LOGGER_NAME)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            ensure_directories()
            log_path = os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME)
            handler = logging.FileHandler(log_path, encoding="utf-8")
        except OSError as exc:
            print(f"Warning: log file unavailable ({exc}); logging to console instead.")
            handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        _logger = logger
    return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        # Logging must never crash the application.
        pass


def _user_text(user):
    if user is None:
        return "-"
    if isinstance(user, dict):
        return str(user.get("StudentId", "-"))
    return str(user)


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={_user_text(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, shutdown...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
