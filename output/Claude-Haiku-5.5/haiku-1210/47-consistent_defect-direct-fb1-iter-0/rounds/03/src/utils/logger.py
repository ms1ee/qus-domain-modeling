"""Operation and system logging.

Operation log: logs/operation.log (user actions such as login, borrowing, data modification).
System log:    logs/system.log    (system events, errors and exceptions).
"""

import logging
import os

from config.settings import FILE_PATHS

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_channels = {}


def _get_logger(channel, filepath):
    """Return a configured logger for the channel, creating its file handler once."""
    if channel in _channels:
        return _channels[channel]
    logger = logging.getLogger(f"library.{channel}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            handler = logging.FileHandler(filepath, encoding="utf-8")
            handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file unavailable ({filepath}): {exc}")
    _channels[channel] = logger
    return logger


def _safe(text):
    """Remove line breaks so each log entry stays on one line."""
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(operation, user, content):
    """Record a key user operation to logs/operation.log."""
    try:
        logger = _get_logger("operation", FILE_PATHS["operation_log"])
        logger.info("user=%s | operation=%s | content=%s",
                    _safe(user if user else "anonymous"), _safe(operation), _safe(content))
    except Exception:
        pass  # Logging must never crash the program


def log_system_event(event, content):
    """Record a system event to logs/system.log."""
    try:
        logger = _get_logger("system", FILE_PATHS["system_log"])
        logger.info("event=%s | %s", _safe(event), _safe(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception to logs/system.log."""
    try:
        logger = _get_logger("system", FILE_PATHS["system_log"])
        logger.error("operation=%s | error=%s", _safe(operation), _safe(content))
    except Exception:
        pass
