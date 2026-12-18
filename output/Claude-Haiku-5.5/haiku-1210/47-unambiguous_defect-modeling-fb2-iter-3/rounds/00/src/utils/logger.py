"""System logging to logs/system.log."""
import logging
import os
import sys

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_configured = False


def _configure():
    """Attach the file handler once; fall back to stderr if the file is unavailable."""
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
        sys.stderr.write(f"Warning: log file unavailable ({exc}); logging to console.\n")
        _logger.addHandler(logging.StreamHandler(sys.stderr))


def _write(level, message):
    _configure()
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def _user_name(user):
    if user is None:
        return "anonymous"
    if isinstance(user, str):
        return user or "anonymous"
    return str(getattr(user, "studentId", None) or "anonymous")


def log_operation(operation, user, content):
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION op={operation} user={_user_name(user)} {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, mode changes...)."""
    _write(logging.INFO, f"SYSTEM event={event} {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write(logging.ERROR, f"ERROR op={operation} {content}")
