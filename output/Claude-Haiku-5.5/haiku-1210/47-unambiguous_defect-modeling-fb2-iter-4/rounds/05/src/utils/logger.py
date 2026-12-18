"""System logging to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler():
    if _logger.handlers:
        return
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.ERROR)
        print(f"[LOG] Cannot write log file ({exc}); logging to stderr instead.", file=sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    _logger.addHandler(handler)


_setup_handler()


def _who(user):
    if user is None:
        return "anonymous"
    if hasattr(user, "student_id"):
        return str(user.student_id)
    return str(user)


def log_operation(operation, user, content):
    """Record a key business operation."""
    _logger.info("OP=%s | USER=%s | %s", operation, _who(user), content)


def log_system_event(event, content):
    """Record a system-level event."""
    _logger.info("EVENT=%s | %s", event, content)


def log_error(operation, content):
    """Record an error or exception."""
    _logger.error("ERROR in %s | %s", operation, content)
