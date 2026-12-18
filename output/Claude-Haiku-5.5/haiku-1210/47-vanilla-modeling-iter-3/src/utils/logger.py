"""System logging to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is None:
            logger = logging.getLogger("library_system")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            if not logger.handlers:
                try:
                    os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                    handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                except OSError:
                    handler = logging.NullHandler()
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            _logger = logger
        return _logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:
        # Logging must never crash the application.
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write("info", f"OPERATION | {operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database init, ...)."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("error", f"ERROR | {operation} | {content}")


def read_recent_logs(count=20):
    """Return the last `count` log lines, [] if no log yet, or None if unreadable."""
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            lines = handle.readlines()
        return [line.rstrip("\n") for line in lines[-count:]]
    except FileNotFoundError:
        return []
    except (PermissionError, OSError, UnicodeDecodeError):
        return None
