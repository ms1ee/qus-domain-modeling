"""Logging helpers writing to logs/operation.log and logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _create_logger(name, path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        handler = logging.NullHandler()
        print(f"Warning: cannot write log file '{path}': {exc}")
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _create_logger("library.system", FILE_PATHS["system_log"])


def _safe_write(logger, level, text):
    """Write a log record; logging failures must never crash the program."""
    try:
        getattr(logger, level)(text)
    except Exception:  # noqa: BLE001
        pass


def log_operation(operation, user, content):
    """Record a key business operation (login, borrowing, data modification...)."""
    text = f"user={user} | operation={operation} | {content}"
    _safe_write(_operation_logger, "info", text)
    _safe_write(_system_logger, "info", f"operation | {text}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database initialisation...)."""
    _safe_write(_system_logger, "info", f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _safe_write(_system_logger, "error", f"operation={operation} | {content}")
