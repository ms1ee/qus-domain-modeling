"""Operation and system logging. Logs go to logs/operation.log and logs/system.log."""
import logging
import os
import threading
from datetime import datetime

from config.settings import FILE_PATHS

LOG_DIR = FILE_PATHS["log_dir"]
_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
_WRITE_LOCK = threading.Lock()


class _AppendFileHandler(logging.Handler):
    """Opens the log file in append mode for every record so the file is always recreated if removed."""

    def __init__(self, path):
        super().__init__()
        self.path = path

    def emit(self, record):
        try:
            message = self.format(record)
            with _WRITE_LOCK:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as handle:
                    handle.write(message + "\n")
        except Exception:
            self.handleError(record)


def _create_logger(name, filename):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = _AppendFileHandler(os.path.join(LOG_DIR, filename))
    handler.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(handler)
    return logger


_operation_logger = _create_logger("library.operation", "operation.log")
_system_logger = _create_logger("library.system", "system.log")


def _safe_text(value):
    text = "" if value is None else str(value)
    return text.replace("\n", " ").replace("\r", " ")[:1000]


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...).

    Each operation is written to logs/operation.log and mirrored to logs/system.log.
    """
    try:
        text = "user=%s | operation=%s | %s"
        args = (_safe_text(user), _safe_text(operation), _safe_text(content))
        _operation_logger.info(text, *args)
        _system_logger.info(text, *args)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event (startup, backup, initialisation, ...)."""
    try:
        _system_logger.info("event=%s | %s", _safe_text(event), _safe_text(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception in logs/system.log."""
    try:
        _system_logger.error("operation=%s | %s", _safe_text(operation), _safe_text(content))
    except Exception:
        pass
