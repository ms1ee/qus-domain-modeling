"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os
import threading

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_setup_lock = threading.Lock()
_setup_done = False


def _ensure_handler():
    """Attach the file handler once. Falls back to a no-op handler if the file is unavailable."""
    global _setup_done
    with _setup_lock:
        if _setup_done:
            return
        _setup_done = True
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        except OSError as exc:
            print(f"Warning: log file unavailable ({exc}). Logging disabled.")
            handler = logging.NullHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        _logger.addHandler(handler)


def _write(level, message):
    _ensure_handler()
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a user-level operation. Never pass passwords as content."""
    _write(logging.INFO, f"OP | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or schema initialisation."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
