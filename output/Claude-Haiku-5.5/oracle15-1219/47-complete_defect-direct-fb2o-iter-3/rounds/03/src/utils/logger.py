"""System logging: key operations, errors and events are appended to logs/system.log."""
import os
from datetime import datetime

from config.settings import FILE_PATHS


def _write(level, message):
    """Append one line to the log file, recreating the folder if necessary."""
    try:
        log_file = FILE_PATHS["log_file"]
        os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] {message}\n"
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
    except Exception:
        pass


def log_operation(operation, user, content):
    _write("INFO", f"OPERATION | {operation} | user={user} | {content}")


def log_system_event(event, content):
    _write("INFO", f"SYSTEM | {event} | {content}")


def log_error(operation, content):
    _write("ERROR", f"ERROR | {operation} | {content}")
