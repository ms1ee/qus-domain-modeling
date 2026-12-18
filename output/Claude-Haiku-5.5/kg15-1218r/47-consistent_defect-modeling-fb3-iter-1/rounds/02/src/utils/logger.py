"""Operation, system and error logging written to the logs directory (FILE_PATHS["log_dir"])."""
import logging
import os
import threading
from datetime import datetime

from config.settings import FILE_PATHS

_lock = threading.Lock()
_cache = {}


def _log_path(filename: str) -> str:
    return os.path.join(FILE_PATHS["log_dir"], filename)


def _get_logger(name: str, path: str) -> logging.Logger:
    """Return a logging.Logger that writes to path (kept for compatibility)."""
    key = os.path.abspath(path)
    with _lock:
        logger = _cache.get(key)
        if logger is not None and logger.handlers and os.path.exists(key):
            return logger
        logger = logging.getLogger(f"library.{name}.{key}")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(os.path.dirname(key), exist_ok=True)
            handler = logging.FileHandler(key, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"[WARNING] Log file unavailable ({key}): {exc}")
        _cache[key] = logger
        return logger


def _write(name: str, path: str, level: int, text: str) -> None:
    """Append one line to the log file at path. Never raises."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level_name = logging.getLevelName(level)
        line = f"{timestamp} | {level_name} | {text}\n"
        with _lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
    except OSError as exc:
        print(f"[WARNING] Could not write log file {path}: {exc}")
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation: str, user: str, content: str) -> None:
    """Record a user operation (login, borrow, data modification, ...) to logs/operation.log."""
    _write("operation", _log_path("operation.log"), logging.INFO,
           f"user={user} | operation={operation} | content={content}")


def log_system_event(event: str, content: str) -> None:
    """Record a system event (startup, shutdown, backup, ...) to logs/system.log."""
    _write("system", _log_path("system.log"), logging.INFO, f"event={event} | content={content}")


def log_error(operation: str, content: str) -> None:
    """Record an error or exception to logs/system.log."""
    _write("system", _log_path("system.log"), logging.ERROR, f"error in {operation} | {content}")
