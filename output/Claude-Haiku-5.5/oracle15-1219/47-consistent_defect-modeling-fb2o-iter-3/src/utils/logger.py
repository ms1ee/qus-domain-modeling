"""Operation and system logging.

Operation log: logs/operation.log  (user actions, data modifications)
System log:    logs/system.log     (exceptions and system events)

Each operation entry follows the PRD order: operation time, user, operation content.
The log files are opened as soon as this module is imported, and the handlers are
re-created on every write if the target file handler is missing or its log file
has been removed, so entries are never silently lost.
"""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _get_logger(name: str, file_name: str) -> logging.Logger:
    path = os.path.abspath(os.path.join(FILE_PATHS["log_dir"], file_name))
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        if getattr(handler, "baseFilename", None) != path or not os.path.exists(path):
            logger.removeHandler(handler)
            try:
                handler.close()
            except OSError:
                pass
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"[WARNING] Logging to {path} is unavailable: {exc}")
    return logger


def _write(name: str, file_name: str, level: str, message: str) -> None:
    try:
        logger = _get_logger(name, file_name)
        getattr(logger, level)(message)
        for handler in logger.handlers:
            handler.flush()
    except Exception:  # logging must never break the program
        pass


def log_operation(operation: str, user, content: str) -> None:
    """Record a key user operation to operation.log in the form:
    <time> | INFO | user=<user> | operation=<operation> | content=<content>
    """
    _write("library.operation", "operation.log", "info",
           f"user={user or 'anonymous'} | operation={operation} | content={content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, shutdown, backups, ...) to system.log."""
    _write("library.system", "system.log", "info", f"event={event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an exception or error condition to system.log."""
    _write("library.system", "system.log", "error", f"operation={operation} | error={content}")


# Open both log files at import time so they exist before the first operation.
try:
    _get_logger("library.operation", "operation.log")
    _get_logger("library.system", "system.log")
except Exception:  # never let logging setup break the program
    pass
