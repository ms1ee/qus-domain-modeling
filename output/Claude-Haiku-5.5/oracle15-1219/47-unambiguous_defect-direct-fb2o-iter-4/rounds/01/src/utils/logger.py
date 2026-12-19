"""System logging: writes operations, system events and errors to logs/system.log."""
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
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    except OSError:
        handler = logging.NullHandler()
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _clean(text):
    return " ".join(str(text).split())


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    who = user if user else "anonymous"
    _write(logging.INFO, f"OPERATION | {operation} | user={who} | {_clean(content)}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database initialization...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {_clean(content)}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(logging.ERROR, f"ERROR | {operation} | {_clean(content)}")
