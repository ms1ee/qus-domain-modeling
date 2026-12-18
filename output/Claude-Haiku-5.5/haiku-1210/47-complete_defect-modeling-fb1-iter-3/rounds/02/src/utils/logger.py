"""Logging of key operations, system events and errors to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _configure():
    if _logger.handlers:
        return
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(
            os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME), encoding="utf-8"
        )
    except OSError as exc:
        sys.stderr.write(f"Warning: log file unavailable ({exc}). Logging to console.\n")
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_configure()


def _write(level, text):
    try:
        _logger.log(level, text)
    except Exception:  # logging must never crash the application
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OP | {operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, mode changes...)."""
    _write(logging.INFO, f"SYS | {event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERR | {operation} | {content}")
