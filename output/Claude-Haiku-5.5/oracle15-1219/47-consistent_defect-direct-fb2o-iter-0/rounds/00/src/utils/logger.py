"""Operation and system logging."""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name, file_path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        handler = logging.FileHandler(file_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({file_path}): {exc}")
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification...)."""
    try:
        _operation_logger.info("user=%s | operation=%s | content=%s", user, operation, content)
    except Exception:  # logging must never crash the program
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database initialisation...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
