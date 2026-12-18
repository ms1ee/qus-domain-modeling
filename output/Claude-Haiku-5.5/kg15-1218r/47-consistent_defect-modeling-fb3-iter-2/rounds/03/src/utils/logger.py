"""Operation and system logging (<log_dir>/operation.log and <log_dir>/system.log)."""

import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
OPERATION_LOG_FILE = "operation.log"
SYSTEM_LOG_FILE = "system.log"


def _get_logger(key: str, filename: str) -> logging.Logger:
    """Return a logger writing to FILE_PATHS['log_dir']/filename (resolved at call time)."""
    log_path = os.path.abspath(os.path.join(FILE_PATHS["log_dir"], filename))
    with _LOCK:
        logger = logging.getLogger(f"library.{key}")
        logger.setLevel(logging.INFO)
        logger.propagate = True
        for handler in list(logger.handlers):
            if (isinstance(handler, logging.FileHandler)
                    and os.path.abspath(handler.baseFilename) == log_path
                    and os.path.exists(log_path)):
                return logger
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
        try:
            os.makedirs(os.path.dirname(log_path), exist_ok=True)
            handler = logging.FileHandler(log_path, encoding="utf-8")
        except OSError:
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        return logger


def _write(key: str, filename: str, level: int, text: str) -> None:
    try:
        _get_logger(key, filename).log(level, text)
    except Exception:  # Logging must never crash the application.
        pass


def log_operation(operation: str, user: str, content: str) -> None:
    """Record a business operation. Written to operation.log and, per PRD 3.4, to system.log."""
    text = f"user={user} | operation={operation} | {content}"
    _write("operation", OPERATION_LOG_FILE, logging.INFO, text)
    _write("system", SYSTEM_LOG_FILE, logging.INFO, f"event=OPERATION | {text}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, database initialisation, ...)."""
    _write("system", SYSTEM_LOG_FILE, logging.INFO, f"event={event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an exception or error condition."""
    _write("system", SYSTEM_LOG_FILE, logging.ERROR, f"operation={operation} | error={content}")
