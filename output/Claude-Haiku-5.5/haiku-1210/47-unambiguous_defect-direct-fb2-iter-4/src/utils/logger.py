"""Audit and system logging written to logs/system.log."""
import datetime
import sys
import threading

from config.settings import FILE_PATHS, ensure_directories

_LOCK = threading.Lock()


def _clean(text) -> str:
    return str(text).replace("\r", " ").replace("\n", " ")


def _write(level: str, message: str):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} | {level:<9} | {_clean(message)}\n"
    try:
        ensure_directories()
        with _LOCK:
            with open(FILE_PATHS["log_file"], "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError as exc:
        print(f"[warning] Unable to write to the log file: {exc}", file=sys.stderr)


def log_operation(operation, user, content):
    """Record a business operation performed by a user."""
    _write("OPERATION", f"{operation} | user={user} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, schema checks)."""
    _write("SYSTEM", f"{event} | {content}")


def log_error(operation, content):
    """Record an exception or error condition."""
    _write("ERROR", f"{operation} | {content}")
