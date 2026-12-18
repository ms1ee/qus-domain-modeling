"""System logging: key operations, errors and events are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"


def _build_logger():
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        print(f"Warning: log file unavailable ({exc}); logging to console instead.")
        handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _user_text(user):
    if user is None:
        return "anonymous"
    student_id = getattr(user, "student_id", None)
    if student_id:
        return str(student_id)
    return str(user)


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={_user_text(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, configuration...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
