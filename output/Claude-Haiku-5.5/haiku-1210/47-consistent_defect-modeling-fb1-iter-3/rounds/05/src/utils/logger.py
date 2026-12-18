"""Operation, system and error logging written to the logs directory."""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name, filename):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(filename), exist_ok=True)
            handler = logging.FileHandler(filename, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file {filename} is unavailable: {exc}")
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info("time_logged | user=%s | operation=%s | %s", user, operation, content)
    except Exception:  # logging must never crash the program
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, database initialisation, backups, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error("operation=%s | %s", operation, content)
    except Exception:
        pass
