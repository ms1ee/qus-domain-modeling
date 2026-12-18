"""System logging: writes operations, errors and system events to logs/system.log."""
import datetime
import os
import sys
import threading

from config.settings import FILE_PATHS

_lock = threading.Lock()


def _write(level: str, operation: str, user, content: str) -> None:
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} | {level:<7} | user={user or '-'} | op={operation} | {content}\n"
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        with _lock:
            with open(FILE_PATHS["log_file"], "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError as exc:
        print(f"[warning] could not write to the system log: {exc}", file=sys.stderr)


def log_operation(operation: str, user, content: str) -> None:
    """Record a user operation (login, borrow, data modification, ...)."""
    _write("INFO", operation, user, str(content))


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, backup, initialisation, ...)."""
    _write("SYSTEM", event, None, str(content))


def log_error(operation: str, content: str) -> None:
    """Record an exception or failure."""
    _write("ERROR", operation, None, str(content))
