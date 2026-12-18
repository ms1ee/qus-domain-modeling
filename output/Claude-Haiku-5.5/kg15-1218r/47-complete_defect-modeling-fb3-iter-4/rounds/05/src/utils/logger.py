"""Logging and audit trail for key operations and exceptions (logs/system.log)."""

import logging
import os
import sys

from config import settings

LOGGER_NAME = "library_system"
_logger = logging.getLogger(LOGGER_NAME)


def _configure_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    try:
        os.makedirs(settings.LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler(sys.stderr)
        print(f"Warning: cannot open log file ({exc}); logging to console.", file=sys.stderr)
    handler.setFormatter(formatter)
    _logger.addHandler(handler)


_configure_logger()


def _format_user(user):
    if user is None or user == "":
        return "anonymous"
    student_id = getattr(user, "student_id", None)
    return str(student_id if student_id is not None else user)


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _logger.info("OPERATION | %s | user=%s | %s", operation, _format_user(user), content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    _logger.info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an exception or failure."""
    _logger.error("ERROR | %s | %s", operation, content)
