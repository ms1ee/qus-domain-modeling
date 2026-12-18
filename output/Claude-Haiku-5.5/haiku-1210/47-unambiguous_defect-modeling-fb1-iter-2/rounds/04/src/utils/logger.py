"""System logging: operations, system events and errors go to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_initialized = False


def _init_logger() -> None:
    global _initialized
    if _initialized:
        return
    _initialized = True
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        print(f"Warning: cannot open log file: {exc}")
        _logger.addHandler(logging.NullHandler())


def _write(level: int, message: str) -> None:
    _init_logger()
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def _user_label(user) -> str:
    if user is None:
        return "anonymous"
    return str(getattr(user, "student_id", user))


def log_operation(operation: str, user, content: str) -> None:
    """Record a key business operation. Never pass passwords as content."""
    _write(logging.INFO, f"OPERATION | {operation} | user={_user_label(user)} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, etc.)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
