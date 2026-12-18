"""Operation and system logging.

Logs are written to <FILE_PATHS['log_dir']>/operation.log and <FILE_PATHS['log_dir']>/system.log.
The directory is resolved at call time so that changes to FILE_PATHS['log_dir'] take effect.
"""
import logging
import os

from config.settings import FILE_PATHS, ensure_directories

_loggers = {}


def _log_path(filename):
    return os.path.join(FILE_PATHS["log_dir"], filename)


def _get_logger(kind, filename):
    path = _log_path(filename)
    if path in _loggers:
        return _loggers[path]
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
    except OSError:
        pass
    ensure_directories()
    logger = logging.getLogger(f"library.{kind}.{path}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    _loggers[path] = logger
    return logger


def _write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...) in operation.log."""
    logger = _get_logger("operation", "operation.log")
    _write(logger, logging.INFO,
           f"user={user or 'anonymous'} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, chart generation, ...) in system.log."""
    logger = _get_logger("system", "system.log")
    _write(logger, logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition in system.log."""
    logger = _get_logger("system", "system.log")
    _write(logger, logging.ERROR, f"error in {operation} | {content}")
