"""Logging and auditing to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_configured = False


def _configure():
    global _configured
    if _configured:
        return
    _configured = True
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: log file unavailable ({exc}). Logging is disabled for this run.")
        _logger.addHandler(logging.NullHandler())


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:
        pass


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")


_configure()
