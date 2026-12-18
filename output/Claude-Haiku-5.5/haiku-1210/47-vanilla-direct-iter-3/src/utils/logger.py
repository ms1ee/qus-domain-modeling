"""System logging to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"


def _build_logger():
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        print(f"Warning: system log file is unavailable ({exc}). Logging to console only.")
        handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


_logger = _build_logger()


def _write(level, message):
    try:
        _logger.log(level, message)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification...)."""
    actor = user if user else "anonymous"
    _write(logging.INFO, f"OP | {operation} | user={actor} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, mode selection...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")


def get_recent_logs(lines=30):
    """Return the last N log lines, an empty list if no log exists, or None on file errors."""
    path = FILE_PATHS["log_file"]
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except (OSError, UnicodeDecodeError) as exc:
        log_error("LOG_READ", str(exc))
        return None
