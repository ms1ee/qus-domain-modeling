"""Logging utilities that write operation, system, and error records to logs/system.log."""
import logging
import os

from config import settings

LOGGER_NAME = "library_system"
_logger = logging.getLogger(LOGGER_NAME)


def _configure_logger():
    if _logger.handlers:
        return
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        os.makedirs(settings.FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(settings.FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(formatter)
        _logger.addHandler(handler)
    except OSError as exc:
        _logger.addHandler(logging.NullHandler())
        print(f"Warning: log file unavailable ({exc}); logging disabled.")


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(operation, user, content):
    """Record a business operation (login, borrow, data modification, ...)."""
    _logger.info("OPERATION | %s | user=%s | %s", _clean(operation), _clean(user), _clean(content))


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode, ...)."""
    _logger.info("SYSTEM | %s | %s", _clean(event), _clean(content))


def log_error(operation, content):
    """Record an exception or error condition."""
    _logger.error("ERROR | %s | %s", _clean(operation), _clean(content))


def read_recent_logs(lines=30):
    """Return the last `lines` log lines, [] if no log exists, or None if unreadable."""
    try:
        with open(settings.FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            content = handle.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except FileNotFoundError:
        return []
    except (PermissionError, OSError, UnicodeDecodeError) as exc:
        log_error("read log", str(exc))
        return None


_configure_logger()
