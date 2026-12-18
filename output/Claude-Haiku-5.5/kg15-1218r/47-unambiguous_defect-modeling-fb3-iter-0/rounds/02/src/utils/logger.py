"""Logging and audit helpers. All records are written to logs/system.log."""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger(_LOGGER_NAME)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: system log unavailable ({exc.__class__.__name__}). Logging is disabled.")
            logger.addHandler(logging.NullHandler())
        _logger = logger
        return logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | op={operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
