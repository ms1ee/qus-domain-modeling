"""Operation, system and error logging to the logs directory."""
import logging
import os

from config.settings import FILE_PATHS


def _build_logger(name, path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        print(f"[WARNING] Log file unavailable ({path}): {exc}")
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info(
            "user=%s | operation=%s | %s", user or "anonymous", operation, content
        )
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition in the system log."""
    try:
        _system_logger.error("error in %s | %s", operation, content)
    except Exception:
        pass
