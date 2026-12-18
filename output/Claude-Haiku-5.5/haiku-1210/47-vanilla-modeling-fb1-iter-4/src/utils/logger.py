"""Logging and auditing to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS
from models.system_log import SystemLog

_LOGGER_NAME = "library_system"
_initialised = False


def _get_logger():
    global _initialised
    logger = logging.getLogger(_LOGGER_NAME)
    if not _initialised:
        _initialised = True
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        except OSError as exc:
            handler = logging.NullHandler()
            print(f"Warning: log file unavailable ({exc}); logs are not persisted.")
        logger.addHandler(handler)
    return logger


def log_operation(operation, user, content):
    """Record a user operation (login, borrow, data modification...)."""
    _get_logger().info("OPERATION | %s | user=%s | %s", operation, user, content)


def log_system_event(event, content):
    """Record a system-level event (startup, backup...)."""
    _get_logger().info("SYSTEM | %s | %s", event, content)


def log_error(operation, content):
    """Record an exception or error condition."""
    _get_logger().error("ERROR | %s | %s", operation, content)


def read_log_entries(limit=50):
    """Return up to ``limit`` most recent log entries as SystemLog objects."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Warning: cannot read log file: {exc}")
        return []

    entries = []
    for line in lines[-limit:]:
        parts = line.rstrip("\n").split(" | ", 2)
        if len(parts) < 3:
            continue
        segments = [segment.strip() for segment in parts[2].split("|")]
        operation_type = segments[1] if len(segments) > 1 else segments[0]
        content = " | ".join(segments[2:]) if len(segments) > 2 else parts[2]
        entries.append(SystemLog(parts[0], operation_type, content))
    return entries
