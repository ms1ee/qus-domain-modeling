"""System logging: operations, system events and errors go to logs/system.log."""
import logging

from config.settings import LOG_DIR, LOG_FILE

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler() -> None:
    if _logger.handlers:
        return
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_setup_handler()


def log_operation(operation, user, content) -> None:
    """Record a key business operation."""
    _logger.info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event, content) -> None:
    """Record a system-level event."""
    _logger.info("SYSTEM | %s | %s", event, content)


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _logger.error("ERROR | %s | %s", operation, content)
