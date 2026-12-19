"""Logging and audit trail for the library system (writes to logs/system.log)."""
import logging
import os

from config.settings import FILE_PATHS


class SystemLogger:
    def __init__(self):
        self._logger = logging.getLogger("library_system")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False
        self._configured = False

    def _configure(self):
        if self._configured:
            return
        self._configured = True
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            self._logger.addHandler(handler)
        except OSError:
            # Logging must never stop the program; keep working without a file.
            self._logger.addHandler(logging.NullHandler())

    def write(self, level, message):
        try:
            self._configure()
            self._logger.log(level, message)
        except Exception:
            pass


_system_logger = SystemLogger()


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _system_logger.write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore...)."""
    _system_logger.write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _system_logger.write(logging.ERROR, f"ERROR | {operation} | {content}")
