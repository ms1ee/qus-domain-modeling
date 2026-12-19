"""Operation and system logging (logs/operation.log and logs/system.log)."""

import logging
import os
import sys

from config.settings import FILE_PATHS


def _build_logger(name, file_path):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        handler = logging.FileHandler(file_path, encoding="utf-8")
    except OSError as exc:
        handler = logging.StreamHandler(sys.stderr)
        print(f"Warning: cannot write log file {file_path}: {exc}", file=sys.stderr)
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


_operation_logger = _build_logger("library.operation", FILE_PATHS["operation_log"])
_system_logger = _build_logger("library.system", FILE_PATHS["system_log"])


def _clean(text) -> str:
    return " ".join(str(text).split())


def log_operation(operation, user, content):
    """Record a key business operation with its actor and content."""
    line = "user=%s | operation=%s | content=%s"
    args = (_clean(user), _clean(operation), _clean(content))
    try:
        _operation_logger.info(line, *args)
        _system_logger.info("audit " + line, *args)
    except Exception:  # logging must never crash the program
        pass


def log_system_event(event, content):
    """Record a system-level event such as startup, backup or database init."""
    try:
        _system_logger.info("event=%s | %s", _clean(event), _clean(content))
    except Exception:
        pass


def log_error(operation, content):
    """Record an exception or error condition."""
    try:
        _system_logger.error("operation=%s | error=%s", _clean(operation), _clean(content))
    except Exception:
        pass
