"""Operation, event and error logging written to logs/system.log.

The log directory is read from FILE_PATHS["log_dir"] on every write, so the
location can be changed at runtime.
"""

import datetime
import os
import threading

from config.settings import FILE_PATHS

LOG_FILE_NAME = "system.log"
_LOCK = threading.Lock()


def _log_path() -> str:
    return os.path.join(FILE_PATHS["log_dir"], LOG_FILE_NAME)


def _write(level, category, user, content) -> bool:
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = str(content).replace("\n", " ")
    line = f"{timestamp} | {level:<5} | {category} | user={user} | {text}\n"
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        with _LOCK:
            with open(_log_path(), "a", encoding="utf-8") as handle:
                handle.write(line)
        return True
    except OSError:
        return False


def log_operation(operation, user, content) -> bool:
    """Record a business operation performed by ``user``."""
    return _write("INFO", f"OP:{operation}", user or "anonymous", content)


def log_system_event(event, content) -> bool:
    """Record a system-level event (startup, backup, shutdown...)."""
    return _write("INFO", f"SYS:{event}", "system", content)


def log_error(operation, content) -> bool:
    """Record an error or exception."""
    return _write("ERROR", f"ERR:{operation}", "system", content)
