"""Operation, event and error logging written to logs/system.log."""
import logging
import os
import sys

from config import settings

_LOGGER_NAME = "library_system"
_logger = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
        except OSError as exc:
            handler = logging.StreamHandler(sys.stderr)
            print(f"Warning: cannot write log file ({exc}); logging to console.", file=sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    _logger = logger
    return logger


def _user_label(user) -> str:
    if user is None:
        return "anonymous"
    if isinstance(user, str):
        return user or "anonymous"
    return str(getattr(user, "studentId", None) or user)


def _write(level: str, message: str):
    # Logging must never crash the application.
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key user operation."""
    _write("info", f"[OPERATION] {operation} | user={_user_label(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, scheduler...)."""
    _write("info", f"[SYSTEM] {event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write("error", f"[ERROR] {operation} | {content}")
