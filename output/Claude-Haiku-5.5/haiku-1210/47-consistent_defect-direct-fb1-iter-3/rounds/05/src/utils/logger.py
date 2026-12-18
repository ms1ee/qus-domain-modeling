"""Operation and system logging to logs/operation.log and logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS


def _create_logger(name, file_name):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(os.path.join(FILE_PATHS["log_dir"], file_name), encoding="utf-8")
        except OSError as exc:
            handler = logging.StreamHandler()
            print(f"Warning: log file unavailable, logging to console instead ({exc}).")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", "operation.log")
_system_logger = _create_logger("library.system", "system.log")


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification, ...)."""
    _operation_logger.info("operation=%s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backups, ...)."""
    _system_logger.info("event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _system_logger.error("error in %s | %s", operation, content)
