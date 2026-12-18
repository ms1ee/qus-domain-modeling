"""System logging: operations, system events and errors are written to logs/system.log."""
import logging

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    try:
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        # Logging must never crash the program; fall back to discarding log records.
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    _logger.addHandler(handler)


_setup_handler()


def log_operation(operation, user, content):
    """Record a key business operation (login, borrow, data modification, ...)."""
    try:
        _logger.info("OPERATION | op=%s | user=%s | content=%s", operation, user, content)
    except Exception:
        pass


def log_system_event(event, content):
    """Record a system-level event (startup, shutdown, backup, ...)."""
    try:
        _logger.info("SYSTEM | event=%s | content=%s", event, content)
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or failure."""
    try:
        _logger.error("ERROR | op=%s | content=%s", operation, content)
    except Exception:
        pass
