"""Operation and system logging. Logs go to logs/operation.log and logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

LOG_DIR = FILE_PATHS["log_dir"]
_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _create_logger(name, filename):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(os.path.join(LOG_DIR, filename), encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", "operation.log")
_system_logger = _create_logger("library.system", "system.log")


def _safe_text(value):
    text = "" if value is None else str(value)
    return text.replace("\n", " ").replace("\r", " ")[:1000]


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info("user=%s | operation=%s | %s",
                               _safe_text(user), _safe_text(operation), _safe_text(content))
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event (startup, backup, initialisation, ...)."""
    try:
        _system_logger.info("event=%s | %s", _safe_text(event), _safe_text(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception."""
    try:
        _system_logger.error("operation=%s | %s", _safe_text(operation), _safe_text(content))
    except Exception:
        pass
