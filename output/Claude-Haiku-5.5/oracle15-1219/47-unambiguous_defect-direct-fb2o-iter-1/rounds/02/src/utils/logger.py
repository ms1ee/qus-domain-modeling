"""System logging: operations, system events and errors are written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = logging.getLogger("library_system")
_logger.setLevel(logging.INFO)
_logger.propagate = False
_configured = False


def _configure():
    """Attach handlers lazily so importing this module has no side effects."""
    global _configured
    if _configured:
        return
    _configured = True
    try:
        os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
        handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(handler)
    except OSError as exc:
        _logger.addHandler(logging.StreamHandler())
        print(f"Warning: log file unavailable ({exc}). Logging to console instead.")


def _write(level, text):
    _configure()
    try:
        _logger.log(level, text)
    except Exception:  # Logging must never crash the program.
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    _write(logging.INFO, f"OPERATION | operation={operation} | user={user or 'anonymous'} | {content}")


def log_system_event(event, content):
    """Record a system-level event (startup, backup, database initialization...)."""
    _write(logging.INFO, f"SYSTEM | event={event} | {content}")


def log_error(operation, content):
    """Record an error or exception."""
    _write(logging.ERROR, f"ERROR | operation={operation} | {content}")


def read_recent_log_lines(count=50):
    """Return the last `count` log lines, or None if the log cannot be read."""
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()
        return [line.rstrip("\n") for line in lines[-count:]]
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        log_error("read_log", str(exc))
        return None
