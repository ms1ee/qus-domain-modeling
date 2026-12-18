"""Operation and system logging to logs/operation.log and logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()
_loggers = {}


def _get_logger(name, path):
    with _lock:
        if name in _loggers:
            return _loggers[name]
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                handler = logging.FileHandler(path, encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"[Warning] Log file is unavailable ({path}): {exc}")
        _loggers[name] = logger
        return logger


def _write(name, path, level, message):
    try:
        _get_logger(name, path).log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data change, ...)."""
    _write(
        "operation",
        FILE_PATHS["operation_log"],
        logging.INFO,
        f"user={user or 'anonymous'} | operation={operation} | {content}",
    )


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database initialisation, ...)."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition in system.log."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
