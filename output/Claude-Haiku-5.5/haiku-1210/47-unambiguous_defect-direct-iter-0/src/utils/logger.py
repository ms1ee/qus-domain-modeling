"""System logging to logs/system.log."""
import logging

from config.settings import FILE_PATHS, ensure_directories

ensure_directories()

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False

if not _logger.handlers:
    try:
        _file_handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        _file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(_file_handler)
    except OSError:
        _logger.addHandler(logging.NullHandler())


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _logger.info("OPERATION %s | user=%s | %s", operation, user or "anonymous", content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, notifications)."""
    _logger.info("SYSTEM %s | %s", event, content)


def log_error(operation, content):
    """Record an exception or failed operation."""
    _logger.error("ERROR %s | %s", operation, content)
