"""System logging to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_LOG_FILE = os.path.join(FILE_PATHS["log_dir"], "system.log")
_logger = logging.getLogger("library_system")


def _setup_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        os.makedirs(os.path.dirname(_LOG_FILE), exist_ok=True)
        handler = logging.FileHandler(_LOG_FILE, encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"Warning: cannot open log file {_LOG_FILE}: {exc}\n")
        handler = logging.NullHandler()
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


_setup_logger()


def current_actor():
    """Return the student ID of the logged-in user, or 'system'."""
    try:
        from services.auth_service import auth_service
    except ImportError:
        return "system"
    user = auth_service.current_user
    return user.student_id if user else "system"


def log_operation(operation, user, content):
    """Record a key business operation."""
    _logger.info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event."""
    _logger.info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception (never includes passwords)."""
    _logger.error("ERROR | %s | %s", operation, content)


def read_log_tail(lines=20):
    """Return the last lines of the log file, or None when it cannot be read."""
    try:
        with open(_LOG_FILE, encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (FileNotFoundError, PermissionError, OSError):
        return None
