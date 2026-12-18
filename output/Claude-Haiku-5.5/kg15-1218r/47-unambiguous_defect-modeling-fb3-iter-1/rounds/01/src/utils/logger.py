"""System logging: operations, system events and errors written to logs/system.log."""
import logging
import os

from config.settings import FILE_PATHS

_logger = None


def _get_logger():
    global _logger
    if _logger is None:
        logger = logging.getLogger("library_system")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            os.makedirs(FILE_PATHS["log_dir"], exist_ok=True)
            handler = logging.FileHandler(FILE_PATHS["log_file"], encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError as exc:
            print(f"Warning: log file unavailable ({exc}). Logging to console only.")
            logger.addHandler(logging.StreamHandler())
        _logger = logger
    return _logger


def _write(level, text):
    try:
        logger = _get_logger()
        if level == logging.ERROR:
            logger.error(text)
        else:
            logger.info(text)
    except Exception:  # logging must never crash the program
        pass


def log_operation(operation, user, content):
    """Record a key business operation performed by a user."""
    actor = getattr(user, "student_id", user) or "anonymous"
    _write(logging.INFO, f"OPERATION={operation} | USER={actor} | {content}")


def log_system_event(event, content):
    """Record a system-level event such as backups or database initialisation."""
    _write(logging.INFO, f"EVENT={event} | {content}")


def log_error(operation, content):
    """Record an exception or failure."""
    _write(logging.ERROR, f"ERROR in {operation} | {content}")
