"""Operation, system and error logging written to the logs directory."""
import logging
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()
_cache = {}


def _get_logger(name: str, path: str) -> logging.Logger:
    with _lock:
        if name in _cache:
            return _cache[name]
        logger = logging.getLogger(f"library.{name}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            try:
                handler = logging.FileHandler(path, encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"[WARNING] Log file unavailable ({path}): {exc}")
        _cache[name] = logger
        return logger


def _write(name: str, path: str, level: int, text: str) -> None:
    try:
        _get_logger(name, path).log(level, text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation: str, user: str, content: str) -> None:
    """Record a user operation (login, borrow, data modification, ...) to logs/operation.log."""
    _write("operation", FILE_PATHS["operation_log"], logging.INFO,
           f"user={user} | operation={operation} | content={content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system event (startup, shutdown, backup, ...) to logs/system.log."""
    _write("system", FILE_PATHS["system_log"], logging.INFO, f"event={event} | content={content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception to logs/system.log."""
    _write("system", FILE_PATHS["system_log"], logging.ERROR, f"error in {operation} | {content}")
