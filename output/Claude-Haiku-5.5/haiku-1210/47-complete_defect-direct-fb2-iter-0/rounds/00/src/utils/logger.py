"""System logging: records key operations and errors to logs/system.log."""
import logging
import os
import threading

from config import settings

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_logger = None


def _get_logger():
    """Return the configured file logger, or None if the log file cannot be opened."""
    global _logger
    if _logger is not None:
        return _logger
    with _lock:
        if _logger is None:
            try:
                os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
                logger = logging.getLogger(_LOGGER_NAME)
                logger.setLevel(logging.INFO)
                logger.propagate = False
                if not logger.handlers:
                    handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
                    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
                    logger.addHandler(handler)
                _logger = logger
            except OSError:
                return None
    return _logger


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def _write(level, message):
    try:
        logger = _get_logger()
        if logger is None:
            return False
        logger.log(level, message)
        return True
    except (OSError, ValueError):
        return False


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION={_clean(operation)} USER={_clean(user)} {_clean(content)}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, shutdown...)."""
    _write(logging.INFO, f"SYSTEM={_clean(event)} {_clean(content)}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR OPERATION={_clean(operation)} {_clean(content)}")
