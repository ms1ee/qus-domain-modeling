"""System logging: operations, system events and errors go to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_logger = logging.getLogger(_LOGGER_NAME)
_logger.setLevel(logging.INFO)
_logger.propagate = False
_configured = False


def _configure():
    """Attach the file handler once. Falls back to stderr if the log file is unavailable."""
    global _configured
    if _configured:
        return
    _configured = True
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler(sys.stderr)
        sys.stderr.write(f"Warning: cannot open log file ({exc}); logging to console.\n")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


def _write(level, message):
    """Write a log record. Logging must never crash the application."""
    try:
        _configure()
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key user operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def current_actor():
    """Return the student ID of the logged-in user, or a placeholder."""
    try:
        from services.auth_service import auth_service
        user = auth_service.current_user
        return user["StudentId"] if user else "anonymous"
    except Exception:
        return "unknown"
