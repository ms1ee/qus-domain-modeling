"""Logging. Operations are written to logs/operation.log and also to logs/system.log;
system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")


def _make_handler(path):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(_FORMAT)
        return handler
    except OSError as exc:
        print(f"Warning: cannot open log file {path}: {exc}")
        return None


_system_handler = _make_handler(FILE_PATHS["system_log"])
_operation_handler = _make_handler(FILE_PATHS["operation_log"])


def _build_logger(name, handlers):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        for handler in handlers:
            if handler is not None:
                logger.addHandler(handler)
    return logger


_system_logger = _build_logger("library.system", [_system_handler])
_operation_logger = _build_logger("library.operation", [_operation_handler, _system_handler])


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
