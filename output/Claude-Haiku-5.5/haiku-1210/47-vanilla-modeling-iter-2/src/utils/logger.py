"""System logging to logs/system.log."""
import logging
import os
import sys

from config.settings import LOG_DIR, LOG_FILE

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _configure():
    if _logger.handlers:
        return
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler(sys.stderr)
        print(f"Warning: cannot open log file ({exc}); logging to console.", file=sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_configure()


def log_operation(operation, user, content):
    """Record a user-level operation (login, borrow, data modification...)."""
    _logger.info("OPERATION=%s | USER=%s | %s", operation, user or "anonymous", content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database mode...)."""
    _logger.info("SYSTEM=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _logger.error("ERROR=%s | %s", operation, content)
