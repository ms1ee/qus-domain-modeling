"""Logging utilities that write operations, system events and errors to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")


def _setup_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()  # logging problems must not disturb the console UI
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    _logger.addHandler(handler)


_setup_logger()


def _user_label(user):
    if user is None:
        return "anonymous"
    if isinstance(user, dict):
        return str(user.get("StudentId") or "anonymous")
    return str(user)


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a business operation performed by a user (student ID, dict or None)."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={_user_label(user)} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, restore, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
