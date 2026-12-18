"""Operation, system and error logging written to the logs directory."""

import logging
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()
_configured = set()
_operator = "anonymous"


def set_current_operator(name):
    """Remember which user is performing operations (used as the log 'user')."""
    global _operator
    with _lock:
        _operator = str(name) if name else "anonymous"


def get_current_operator():
    return _operator


def _clean(text):
    return " ".join(str(text).split())


def _get_logger(channel, filename):
    logger = logging.getLogger(f"library.{channel}")
    with _lock:
        if channel not in _configured:
            _configured.add(channel)
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(
                    os.path.join(FILE_PATHS["log_dir"], filename), encoding="utf-8"
                )
            except OSError as exc:
                print(f"Warning: cannot write {filename} ({exc.__class__.__name__}); logging disabled.")
                handler = logging.NullHandler()
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
    return logger


def log_operation(operation, user, content):
    """Record a business operation to logs/operation.log."""
    try:
        _get_logger("operation", "operation.log").info(
            "user=%s | operation=%s | content=%s",
            _clean(user or "anonymous"),
            _clean(operation),
            _clean(content),
        )
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system event to logs/system.log."""
    try:
        _get_logger("system", "system.log").info("event=%s | content=%s", _clean(event), _clean(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an error or exception to logs/system.log."""
    try:
        _get_logger("system", "system.log").error("ERROR | operation=%s | %s", _clean(operation), _clean(content))
    except Exception:
        pass
