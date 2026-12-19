"""System logging: key operations, errors and events go to logs/system.log."""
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
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


def _write(level, message):
    try:
        _setup_handler()
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
