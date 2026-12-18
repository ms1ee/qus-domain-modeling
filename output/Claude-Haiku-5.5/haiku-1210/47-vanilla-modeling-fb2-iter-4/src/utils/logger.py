"""System logging to logs/system.log."""
import logging
import os
import sys
from collections import deque

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _configure_logger():
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"[WARNING] Log file unavailable ({exc}); logging to console.\n")
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_configure_logger()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, notifications, ...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def read_recent_logs(count=30):
    """Return the last `count` log lines, [] if no log exists, or None on read failure."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as fh:
            return list(deque(fh, maxlen=count))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        return None
