"""System logging to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS


class SystemLogger:
    """Wraps a file logger for key operations and exceptions."""

    def __init__(self):
        self._logger = logging.getLogger("library_system")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False
        self._setup()

    def _setup(self):
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            self._logger.addHandler(handler)
        except OSError as exc:
            fallback = logging.StreamHandler(sys.stderr)
            fallback.setLevel(logging.WARNING)
            fallback.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            self._logger.addHandler(fallback)
            print(f"Warning: log file unavailable ({exc}); logging to console.", file=sys.stderr)

    def info(self, message):
        try:
            self._logger.info(message)
        except Exception:
            pass

    def error(self, message):
        try:
            self._logger.error(message)
        except Exception:
            pass


system_logger = SystemLogger()


def _user_label(user):
    if user is None:
        return "anonymous"
    if hasattr(user, "studentId"):
        return str(user.studentId)
    return str(user)


def log_operation(operation, user, content):
    """Record a key business operation."""
    system_logger.info(f"OPERATION | {operation} | user={_user_label(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    system_logger.info(f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    system_logger.error(f"ERROR | {operation} | {content}")
