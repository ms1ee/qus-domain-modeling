"""Operation and system logging.

Operation log: logs/operation.log  (user actions, data modifications)
System log:    logs/system.log     (exceptions and system events)
"""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name: str, file_name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    path = os.path.join(FILE_PATHS["log_dir"], file_name)
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"[WARNING] Logging to {path} is unavailable: {exc}")
    return logger


_operation_logger = _build_logger("library.operation", "operation.log")
_system_logger = _build_logger("library.system", "system.log")


def _write(logger: logging.Logger, level: str, message: str) -> None:
    try:
        getattr(logger, level)(message)
    except Exception:  # logging must never break the program
        pass


def log_operation(operation: str, user, content: str) -> None:
    """Record a key user operation (login, borrow, data modification, ...)."""
    _write(_operation_logger, "info",
           f"operation={operation} | user={user or 'anonymous'} | content={content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, shutdown, backups, ...)."""
    _write(_system_logger, "info", f"event={event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an exception or error condition."""
    _write(_system_logger, "error", f"operation={operation} | error={content}")
