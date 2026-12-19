"""System logging: operations, system events and errors go to logs/system.log."""
import logging
import threading

from config.settings import FILE_PATHS, ensure_directories

_LOGGER_NAME = "library_system"
_lock = threading.Lock()
_logger = None


def _get_logger():
    global _logger
    with _lock:
        if _logger is None:
            logger = logging.getLogger(_LOGGER_NAME)
            logger.setLevel(logging.INFO)
            logger.propagate = False
            if not logger.handlers:
                try:
                    ensure_directories()
                    handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
                    handler.setFormatter(
                        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
                    )
                    logger.addHandler(handler)
                except OSError as exc:
                    print(f"Warning: log file unavailable ({exc}); logging to console.")
                    logger.addHandler(logging.StreamHandler())
            _logger = logger
        return _logger


def _write(level, message):
    try:
        _get_logger().log(level, message)
    except Exception:
        # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    _write(logging.INFO, f"OPERATION | {operation} | user={user or 'system'} | {content}")


def log_system_event(event, content):
    _write(logging.INFO, f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write(logging.ERROR, f"ERROR | {operation} | {content}")
