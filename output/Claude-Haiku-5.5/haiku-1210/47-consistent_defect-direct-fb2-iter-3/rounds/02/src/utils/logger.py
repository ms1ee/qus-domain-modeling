"""Operation, system and error logging to the logs directory."""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_LOGGERS = {}


def _get_logger(name, filename):
    """Return a logger writing to <log_dir>/<filename>, or None if the file cannot be opened.

    The handler is re-created whenever the target path changes.
    """
    try:
        log_dir = FILE_PATHS["log_dir"]
        path = os.path.join(log_dir, filename)
        cached = _LOGGERS.get(name)
        if cached is not None and cached[0] == path:
            return cached[1]
        os.makedirs(log_dir, exist_ok=True)
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        for old_handler in list(logger.handlers):
            logger.removeHandler(old_handler)
            old_handler.close()
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)
        _LOGGERS[name] = (path, logger)
        return logger
    except OSError as exc:
        print(f"Warning: logging to {filename} is unavailable: {exc}")
        return None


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
    """Record a business operation in logs/operation.log and also in logs/system.log (audit trail)."""
    message = f"user={user} | operation={operation} | {content}"
    ok_operation = _write("operation", "operation.log", logging.INFO, message)
    ok_system = _write("system", "system.log", logging.INFO, f"operation {message}")
    return ok_operation or ok_system


def log_system_event(event, content):
    """Record a system event (startup, backup, database mode, ...)."""
    return _write("system", "system.log", logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception in logs/system.log."""
    return _write("system", "system.log", logging.ERROR, f"error in {operation} | {content}")
