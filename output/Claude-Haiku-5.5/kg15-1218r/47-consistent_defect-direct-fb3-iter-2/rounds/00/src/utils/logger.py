"""Operation and system logging to logs/operation.log and logs/system.log."""

import logging
import os

from config.settings import FILE_PATHS

_current_actor = "anonymous"
_loggers = {}


def set_current_actor(student_id):
    """Remember who is currently logged in so services can attribute log entries."""
    global _current_actor
    _current_actor = student_id or "anonymous"


def get_current_actor():
    return _current_actor


def _get_logger(name, filename):
    if name in _loggers:
        return _loggers[name]
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: cannot open log file {filename}: {exc}")
    _loggers[name] = logger
    return logger


def _write(logger_name, filename, level, message):
    try:
        _get_logger(logger_name, filename).log(level, message)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrowing, data modification...)."""
    _write("operation", "operation.log", logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    _write("system", "system.log", logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write("system", "system.log", logging.ERROR, f"error in {operation} | {content}")
