"""Operation and system logging.

Operation logs go to logs/operation.log; system events and errors go to logs/system.log.
"""

import logging
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()


def _get_logger(name, path):
    with _lock:
        logger = logging.getLogger(f"library.{name}")
        if not logger.handlers:
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                handler = logging.FileHandler(path, encoding="utf-8")
                handler.setFormatter(
                    logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
                )
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: cannot write log file '{path}': {exc}")
        return logger


def _write(name, path, level, message):
    try:
        _get_logger(name, path).log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a user-level business operation."""
    message = f"[{operation}] user={user or 'anonymous'} | {content}"
    _write("operation", FILE_PATHS["operation_log"], logging.INFO, message)
    _write("system", FILE_PATHS["system_log"], logging.INFO, message)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, etc.)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"[{event}] {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"[ERROR:{operation}] {content}")
