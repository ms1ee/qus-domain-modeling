"""System logging to logs/system.log. Logging never raises into the caller."""
import logging
import os
import threading

from config import settings

_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is not None:
            return _logger
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc}); logs are not being written.")
                logger.addHandler(logging.NullHandler())
        _logger = logger
        return logger


def _write(level, message):
    try:
        logger = _get_logger()
        if level == "ERROR":
            logger.error(message)
        else:
            logger.info(message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write("INFO", f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup)."""
    _write("INFO", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("ERROR", f"ERROR | {operation} | {content}")


def read_log_tail(lines=30):
    """Return the last `lines` log lines, or None if the file cannot be read."""
    try:
        with open(settings.FILE_PATHS["log_file"], encoding="utf-8") as fh:
            content = fh.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (OSError, UnicodeDecodeError):
        return None
