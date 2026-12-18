"""Operation and system logging. Log files live in the logs/ directory."""
import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


def _build_logger(name, path):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: cannot open log file {path}: {exc}")
            logger.addHandler(logging.NullHandler())
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def _write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write(
        _operation_logger,
        logging.INFO,
        f"user={user or 'anonymous'} | operation={operation} | {content}",
    )


def log_system_event(event, content):
    """Record a system event such as start-up, shutdown or backups."""
    _write(_system_logger, logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(_system_logger, logging.ERROR, f"operation={operation} | {content}")
