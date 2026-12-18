"""Operation and system logging."""

import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name: str, file_name: str) -> logging.Logger:
    """Create (once) a logger that writes to a file inside the log directory."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    log_dir = FILE_PATHS["log_dir"]
    path = os.path.join(log_dir, file_name)
    try:
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler()
        print(f"Warning: cannot open log file {path}: {exc}")
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", "operation.log")
_system_logger = _build_logger("library.system", "system.log")


def log_operation(operation: str, user, content: str) -> None:
    """Record a business operation (login, borrow, data modification, ...)."""
    try:
        _operation_logger.info("user=%s | operation=%s | %s", user or "anonymous", operation, content)
    except Exception:  # logging must never break the program
        pass


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, shutdown, backups, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    try:
        _system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
