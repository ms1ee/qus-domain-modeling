"""System logging to logs/system.log."""
import logging
import os

from config.settings import LOG_DIR, LOG_FILE

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_initialized = False


def _initialize():
    """Attach the file handler once. Falls back to a null handler if the file cannot be opened."""
    global _initialized
    if _initialized:
        return
    _initialized = True
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        _logger.addHandler(handler)
    except (OSError, PermissionError) as exc:
        print(f"Warning: log file unavailable ({exc}). Logging disabled.")
        _logger.addHandler(logging.NullHandler())


def _write(level, message):
    """Write a log record. Logging must never crash the program."""
    try:
        _initialize()
        _logger.log(level, message)
    except Exception:  # noqa: BLE001 - logging failures must be silent
        pass


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or '-'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(lines=20):
    """Return the last `lines` log lines, or None if the file cannot be read."""
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (FileNotFoundError, PermissionError, OSError):
        return None
