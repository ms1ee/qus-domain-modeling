"""System logging to logs/system.log. Logging never stops the program."""

import logging
import os

from config.settings import FILE_PATHS

_LOGGER_NAME = "library_system"


def _build_logger() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    except OSError as exc:
        print(f"[WARNING] Log file unavailable ({exc}); events will not be written to disk.")
        handler = logging.NullHandler()
    logger.addHandler(handler)
    return logger


def _write(level: int, message: str) -> None:
    try:
        _build_logger().log(level, message)
    except Exception:  # Logging must never crash the program.
        pass


def _user_label(user) -> str:
    if user is None:
        return "anonymous"
    if isinstance(user, str):
        return user or "anonymous"
    return str(getattr(user, "student_id", "unknown"))


def log_operation(operation: str, user, content: str) -> None:
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | {operation} | user={_user_label(user)} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event such as startup or backup."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
