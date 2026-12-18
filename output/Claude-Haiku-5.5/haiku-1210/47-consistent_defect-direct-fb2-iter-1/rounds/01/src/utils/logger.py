"""Operation and system logging.

operation.log : user actions (login, borrowing, data modification ...)
system.log    : system events, exceptions, errors and copies of key operations
"""
import logging
import os

from config.settings import FILE_PATHS


def _build_logger(name, filename):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"[Warning] Cannot open log file {filename}: {exc}")
    return logger


operation_logger = _build_logger("library.operation", "operation.log")
system_logger = _build_logger("library.system", "system.log")


def log_operation(operation, user, content):
    """Record a user operation in logs/operation.log and logs/system.log."""
    user_text = user if user else "guest"
    try:
        operation_logger.info("user=%s | operation=%s | content=%s", user_text, operation, content)
        system_logger.info("user=%s | operation=%s | content=%s", user_text, operation, content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event in logs/system.log."""
    try:
        system_logger.info("event=%s | content=%s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception in logs/system.log."""
    try:
        system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
