"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_setup_handler()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
