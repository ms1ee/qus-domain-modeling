"""File-based logging for operations, system events and errors."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()
_loggers = {}
_session = {"user": "anonymous"}


def set_session_user(user):
    """Remember the currently logged-in user for operation logs."""
    _session["user"] = user or "anonymous"


def get_session_user():
    return _session["user"]


def _get_logger(name, filename):
    with _lock:
        if name in _loggers:
            return _loggers[name]
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(
                    os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8"
                )
                handler.setFormatter(
                    logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
                )
                logger.addHandler(handler)
            except OSError as exc:
                logger.addHandler(logging.NullHandler())
                print(f"[warning] Log file {filename} is unavailable: {exc}")
        _loggers[name] = logger
        return logger


def _write(name, filename, level, message):
    try:
        _get_logger(name, filename).log(level, message)
    except Exception as exc:  # logging must never crash the program
        print(f"[warning] Logging failed: {exc}")


def log_operation(operation, user, content):
    """Record a business operation in logs/operation.log."""
    _write("operation", "operation.log", logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system event in logs/system.log."""
    _write("system", "system.log", logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception in logs/system.log."""
    _write("system", "system.log", logging.ERROR, f"error in {operation} | {content}")
