"""Operation and system logging. Log files live in FILE_PATHS['log_dir'].

The file handler is rebuilt whenever the resolved path changes or the log file has
disappeared, so records are always written to the current logs/operation.log and
logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_OPERATION_LOGGER = "library.operation"
_SYSTEM_LOGGER = "library.system"
_OPERATION_FILE = "operation.log"
_SYSTEM_FILE = "system.log"


def _get_logger(name, file_name):
    """Return a logger writing to log_dir/file_name."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    target = os.path.join(FILE_PATHS["log_dir"], file_name)
    if getattr(logger, "target_path", None) == target and logger.handlers and os.path.exists(target):
        return logger
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.target_path = target
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        handler = logging.FileHandler(target, encoding="utf-8")
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({target}): {exc}")
    return logger


def log_operation(operation, user, content):
    """Record a key business operation (user login, book borrowing, data modification...)
    with time, user, operation and content into logs/operation.log."""
    try:
        _get_logger(_OPERATION_LOGGER, _OPERATION_FILE).info(
            "user=%s | operation=%s | content=%s", user, operation, content)
    except Exception:  # logging must never crash the program
        pass


def log_system_event(event, content):
    """Record a system-level event into logs/system.log."""
    try:
        _get_logger(_SYSTEM_LOGGER, _SYSTEM_FILE).info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition into logs/system.log."""
    try:
        _get_logger(_SYSTEM_LOGGER, _SYSTEM_FILE).error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
