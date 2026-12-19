"""Logging helpers that record key operations and errors in logs/system.log."""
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
    except OSError as exc:
        print(f"[WARN] Log file unavailable ({exc}). Logging to console only.")
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(operation, user, content):
    """Record a user-level operation."""
    _configure()
    _logger.info("OPERATION | %s | user=%s | %s", operation, user, _clean(content))


def log_system_event(event, content):
    """Record a system-level event."""
    _configure()
    _logger.info("SYSTEM | %s | %s", event, _clean(content))


def log_error(operation, content):
    """Record an error or exception."""
    _configure()
    _logger.error("ERROR | %s | %s", operation, _clean(content))
