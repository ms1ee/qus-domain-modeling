"""Operation and system logging.

Operation events go to logs/operation.log, system events and errors to logs/system.log.
"""
import logging

from config.settings import FILE_PATHS, ensure_directories


def _build_logger(name, file_path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        ensure_directories()
        handler = logging.FileHandler(file_path, encoding="utf-8")
    except OSError as exc:
        print(f"Warning: log file unavailable ({file_path}): {exc}")
        handler = logging.NullHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


_OPERATION_LOGGER = _build_logger("library.operation", FILE_PATHS["operation_log"])
_SYSTEM_LOGGER = _build_logger("library.system", FILE_PATHS["system_log"])


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _OPERATION_LOGGER.info("%s | user=%s | %s", operation, user or "anonymous", content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    try:
        _SYSTEM_LOGGER.info("%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception."""
    try:
        _SYSTEM_LOGGER.error("%s | %s", operation, content)
    except Exception:
        pass
