"""Operation and system logging. Logs go to logs/operation.log and logs/system.log."""
import logging

from config.settings import FILE_PATHS, ensure_directories

_loggers = {}


def _get_logger(name, path):
    if name in _loggers:
        return _loggers[name]
    ensure_directories()
    logger = logging.getLogger(f"library.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
    _loggers[name] = logger
    return logger


def _write(logger, level, message):
    try:
        logger.log(level, message)
    except Exception:  # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    logger = _get_logger("operation", FILE_PATHS["operation_log"])
    _write(logger, logging.INFO,
           f"user={user or 'anonymous'} | operation={operation} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, chart generation, ...)."""
    logger = _get_logger("system", FILE_PATHS["system_log"])
    _write(logger, logging.INFO, f"event={event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    logger = _get_logger("system", FILE_PATHS["system_log"])
    _write(logger, logging.ERROR, f"error in {operation} | {content}")
