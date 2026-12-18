"""System logging: operations, system events and errors written to logs/system.log."""
import logging
import threading

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_init_lock = threading.Lock()
_initialized = False


def _init_logger() -> None:
    global _initialized
    with _init_lock:
        if _initialized:
            return
        _initialized = True
        try:
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            _logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file is unavailable ({exc}). Logging to console disabled.")
            _logger.addHandler(logging.NullHandler())


def _write(level: int, message: str) -> None:
    _init_logger()
    try:
        _logger.log(level, message)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content) -> None:
    """Record a key business operation."""
    _write(logging.INFO, f"OPERATION | op={operation} | user={user} | {content}")


def log_system_event(event, content) -> None:
    """Record a system-level event (startup, backup, notification...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content) -> None:
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | op={operation} | {content}")
