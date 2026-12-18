"""Operation, system and error logging (logs/operation.log and logs/system.log)."""
import logging
import os

from config.settings import FILE_PATHS

_OPERATION_LOG = os.path.join(FILE_PATHS["log_dir"], "operation.log")
_SYSTEM_LOG = os.path.join(FILE_PATHS["log_dir"], "system.log")


def _create_logger(name, path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        print(f"Warning: log file unavailable ({path}): {exc}")
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", _OPERATION_LOG)
_system_logger = _create_logger("library.system", _SYSTEM_LOG)


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _operation_logger.info(f"user={user or 'guest'} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _system_logger.info(f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure for later diagnosis."""
    _system_logger.error(f"error in {operation} | {content}")
