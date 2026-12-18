"""Operation and system logging (logs/operation.log and logs/system.log)."""
import logging
import threading

from config.settings import FILE_PATHS, ensure_directories

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_loggers = {}
_lock = threading.Lock()


def _get_logger(name, path):
    with _lock:
        cached = _loggers.get(name)
        if cached is not None:
            return cached
        ensure_directories()
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                handler = logging.FileHandler(path, encoding="utf-8")
                handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            except OSError:
                handler = logging.NullHandler()
            logger.addHandler(handler)
        _loggers[name] = logger
        return logger


def _write(name, path, level, message):
    try:
        _get_logger(name, path).log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write("library.operation", FILE_PATHS["operation_log"], logging.INFO,
           f"{operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system event (startup, backup, database initialisation, ...)."""
    _write("library.system", FILE_PATHS["system_log"], logging.INFO, f"{event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write("library.system", FILE_PATHS["system_log"], logging.ERROR,
           f"ERROR {operation} | {content}")
