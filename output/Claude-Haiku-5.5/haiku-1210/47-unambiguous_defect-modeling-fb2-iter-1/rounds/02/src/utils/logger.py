"""System logging to logs/system.log. Logging never crashes the program."""
import logging

from config.settings import FILE_PATHS, ensure_directories

_logger: logging.Logger | None = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        lg = logging.getLogger("library_system")
        lg.setLevel(logging.INFO)
        lg.propagate = False
        try:
            ensure_directories()
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            lg.addHandler(handler)
        except OSError:
            lg.addHandler(logging.NullHandler())
        _logger = lg
    return _logger


def _write(level: int, message: str) -> None:
    try:
        _get_logger().log(level, message)
    except Exception:  # logging must never break the application
        pass


def log_operation(operation: str, user, content: str) -> None:
    """Record a key business operation."""
    user_text = getattr(user, "student_id", user)
    _write(logging.INFO, f"OPERATION | {operation} | user={user_text} | {content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, shutdown, backups...)."""
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
