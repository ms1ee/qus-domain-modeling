"""Operation, system and error logging to the logs directory."""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_LOGGERS = {}


def _get_logger(name, filename):
    """Return a configured logger writing to logs/<filename>, or None if unavailable."""
    if name in _LOGGERS:
        return _LOGGERS[name]
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8")
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: logging to {filename} is unavailable: {exc}")
        logger = None
    _LOGGERS[name] = logger
    return logger


def _write(name, filename, level, message):
    try:
        logger = _get_logger(name, filename)
        if logger is None:
            return False
        logger.log(level, message)
        return True
    except Exception:  # logging must never crash the application
        return False


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    return _write("operation", "operation.log", logging.INFO,
                  f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system event (startup, backup, database mode, ...)."""
    return _write("system", "system.log", logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    return _write("system", "system.log", logging.ERROR, f"error in {operation} | {content}")
