"""Operation and system logging. Logging never raises exceptions to callers."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_LOCK = threading.Lock()
_loggers = {}


def _get_logger(name, filename):
    """Return a configured logger that writes to logs/<filename>."""
    with _LOCK:
        if name in _loggers:
            return _loggers[name]
        logger = logging.getLogger(f"library_system.{name}")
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
                print(f"[WARNING] Log file unavailable ({filename}): {exc}")
        _loggers[name] = logger
        return logger


def _write(name, filename, level, text):
    try:
        _get_logger(name, filename).log(level, text)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification...) to logs/operation.log."""
    _write("operation", "operation.log", logging.INFO,
           f"user={user} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system event to logs/system.log."""
    _write("system", "system.log", logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error to logs/system.log."""
    _write("system", "system.log", logging.ERROR, f"error in {operation} | {content}")
