"""Logging: operation log (logs/operation.log) and system log (logs/system.log)."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _create_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            sys.stderr.write(f"[warning] Log file unavailable ({path}): {exc}\n")
            logger.addHandler(logging.NullHandler())
    return logger


_system_logger = _create_logger("library.system", FILE_PATHS["system_log"])
_operation_logger = _create_logger("library.operation", FILE_PATHS["operation_log"])


def _safe_write(logger, level, message):
    """Write a log record; logging problems must never crash the program."""
    try:
        logger.log(level, message)
    except Exception:  # noqa: BLE001
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    user_text = user if user else "anonymous"
    _safe_write(_operation_logger, logging.INFO,
                f"user={user_text} | operation={operation} | content={content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _safe_write(_system_logger, logging.INFO, f"event={event} | content={content}")


def log_error(operation, content):
    """Record an error or exception."""
    _safe_write(_system_logger, logging.ERROR, f"error in operation={operation} | {content}")
