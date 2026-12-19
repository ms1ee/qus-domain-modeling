"""System logging to logs/system.log."""
import logging

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    try:
        import os
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_setup_handler()


def log_operation(operation, user, content):
    """Record a key business operation."""
    _logger.info("OPERATION | op=%s | user=%s | %s", operation, user or "anonymous", content)


def log_system_event(event, content=""):
    """Record a system-level event (startup, backup, database init...)."""
    _logger.info("SYSTEM | event=%s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _logger.error("ERROR | op=%s | %s", operation, content)
