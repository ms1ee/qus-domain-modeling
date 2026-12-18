"""System logging: key operations, errors and system events go to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_setup_lock = threading.Lock()
_configured = False


def _get_logger():
    global _configured
    logger = logging.getLogger(_LOGGER_NAME)
    with _setup_lock:
        if not _configured:
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(
                    os.path.join(FILE_PATHS["log_dir"], "system.log"), encoding="utf-8"
                )
            except OSError as exc:
                handler = logging.StreamHandler()
                print(f"Warning: log file unavailable ({exc}); logging to console.")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
            _configured = True
    return logger


def _actor_text(user):
    if user is None:
        return "system"
    return str(getattr(user, "student_id", user))


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        # Logging must never break the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={_actor_text(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
