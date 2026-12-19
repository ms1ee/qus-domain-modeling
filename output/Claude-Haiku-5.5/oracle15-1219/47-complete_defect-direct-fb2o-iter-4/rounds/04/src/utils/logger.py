"""System logging. Key operations and exceptions are written to logs/system.log."""
import logging
import threading

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_configured = False


def _get_logger():
    global _configured
    logger = logging.getLogger(_LOGGER_NAME)
    with _lock:
        if not _configured:
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                import os

                os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
                handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                handler.setFormatter(
                    logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
                )
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file is unavailable ({exc}).")
            _configured = True
    return logger


def _write(level, message):
    try:
        getattr(_get_logger(), level)(message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a user-level operation."""
    _write("info", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode...)."""
    _write("info", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write("error", f"ERROR | {operation} | {content}")
