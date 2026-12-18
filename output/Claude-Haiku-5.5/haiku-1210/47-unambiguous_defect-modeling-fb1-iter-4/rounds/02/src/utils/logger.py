"""Operation, event and error logging written to logs/system.log."""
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
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
