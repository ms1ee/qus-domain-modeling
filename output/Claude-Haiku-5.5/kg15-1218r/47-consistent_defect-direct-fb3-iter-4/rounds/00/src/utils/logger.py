"""Operation and system logging. Operation log: logs/operation.log; system/error log: logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS


def _build_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: cannot open log file {path}: {exc}")
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info("user=%s | operation=%s | content=%s", user, operation, content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, database, backup, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or failure."""
    try:
        _system_logger.error("error in %s | %s", operation, content)
    except Exception:
        pass
