"""Operation and system logging."""
import logging
import os

from config.settings import LOG_DIR, OPERATION_LOG_FILE, SYSTEM_LOG_FILE

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_loggers = {}


def _get_logger(name, path):
    """Return a configured logger that writes to the given file."""
    if name in _loggers:
        return _loggers[name]
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
        except OSError as exc:
            print(f"Warning: logging to {path} is unavailable ({exc}).")
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
    _loggers[name] = logger
    return logger


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification...)."""
    _get_logger("operation", OPERATION_LOG_FILE).info(
        "operation=%s | user=%s | content=%s", _clean(operation), _clean(user), _clean(content)
    )


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database status...)."""
    _get_logger("system", SYSTEM_LOG_FILE).info("event=%s | %s", _clean(event), _clean(content))


def log_error(operation, content):
    """Record an exception or error condition."""
    _get_logger("system", SYSTEM_LOG_FILE).error("error in %s | %s", _clean(operation), _clean(content))
