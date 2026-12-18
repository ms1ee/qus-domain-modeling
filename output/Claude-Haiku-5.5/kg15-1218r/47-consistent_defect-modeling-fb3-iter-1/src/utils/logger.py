"""Operation, system and error logging written to the logs directory (FILE_PATHS["log_dir"])."""
import logging
import os
import threading
from datetime import datetime

from config.settings import FILE_PATHS

_lock = threading.Lock()
_cache = {}
_audit_logger = logging.getLogger("library.audit")
# Paths we last published into FILE_PATHS; used to detect explicit overrides of individual log keys.
_published = {
    "operation_log": FILE_PATHS["operation_log"],
    "system_log": FILE_PATHS["system_log"],
}


def _log_path(filename: str) -> str:
    """Resolve the log file path from FILE_PATHS["log_dir"] (or an explicit per-file override)."""
    key = "operation_log" if filename == "operation.log" else "system_log"
    derived = os.path.join(FILE_PATHS["log_dir"], filename)
    current = FILE_PATHS.get(key)
    if current and current != _published.get(key) and current != derived:
        return current
    FILE_PATHS[key] = derived
    _published[key] = derived
    return derived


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
        os.makedirs(os.path.dirname(key), exist_ok=True)
        handler = logging.FileHandler(key, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        _cache[key] = logger
        return logger


def _level_name(level) -> str:
    if isinstance(level, int):
        return logging.getLevelName(level)
    return str(level).upper()


def _write(name: str, path: str, level, text: str) -> bool:
    """Append one line to the log file at path. Returns True on success, False on failure."""
    level_value = level if isinstance(level, int) else logging.getLevelName(str(level).upper())
    if not isinstance(level_value, int):
        level_value = logging.INFO
    try:
        _audit_logger.log(level_value, f"[{name}] {text}")
    except Exception:
        pass
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{timestamp} | {_level_name(level)} | {text}\n"
        with _lock:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
        return True
    except (OSError, ValueError) as exc:
        print(f"[WARNING] Could not write log file {path}: {exc}")
        return False
    except Exception as exc:  # logging must never crash the program
        print(f"[WARNING] Unexpected logging failure: {exc}")
        return False


def log_operation(operation: str, user: str, content: str) -> bool:
    """Record a user operation (login, borrow, data modification, ...) to logs/operation.log."""
    return _write("operation", _log_path("operation.log"), logging.INFO,
                  f"user={user} | operation={operation} | content={content}")


def log_system_event(event: str, content: str) -> bool:
    """Record a system event (startup, shutdown, backup, ...) to logs/system.log."""
    return _write("system", _log_path("system.log"), logging.INFO, f"event={event} | content={content}")


def log_error(operation: str, content: str) -> bool:
    """Record an error or exception to logs/system.log."""
    return _write("system", _log_path("system.log"), logging.ERROR, f"error in {operation} | {content}")
