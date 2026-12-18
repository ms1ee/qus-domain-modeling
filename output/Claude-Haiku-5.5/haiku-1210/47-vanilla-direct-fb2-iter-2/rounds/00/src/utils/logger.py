"""System logging: operations, system events and errors written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _setup_handler() -> None:
    try:
        log_dir = FILE_PATHS["log_dir"]
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(os.path.join(log_dir, LOG_FILE_NAME), encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        _logger.addHandler(handler)
    except OSError:
        _logger.addHandler(logging.NullHandler())


if not _logger.handlers:
    _setup_handler()


def _write(level, message: str) -> None:
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content) -> None:
    """Record a user-initiated operation (login, borrow, data modification, ...)."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event (startup, backup, restore, ...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")


def read_recent_logs(lines=30):
    """Return the last `lines` log lines, or None if the log file cannot be read."""
    path = os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.readlines()
        return [line.rstrip("\n") for line in content[-lines:]]
    except FileNotFoundError:
        return None
    except (PermissionError, OSError):
        return None
