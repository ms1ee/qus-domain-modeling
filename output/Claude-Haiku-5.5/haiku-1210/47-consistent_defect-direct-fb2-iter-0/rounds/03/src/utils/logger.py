"""Operation and system logging."""

import logging
import os

from config.settings import FILE_PATHS

_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


class _RoutingHandler(logging.Handler):
    """Writes to <log_dir>/<file_name>, resolving the location on every write.

    If the working directory or the configured log directory changes, subsequent
    records go to the new location instead of the one used at import time.
    """

    def __init__(self, file_name: str) -> None:
        super().__init__()
        self.file_name = file_name
        self._path = None
        self._file_handler = None
        self.setFormatter(logging.Formatter(_FORMAT))

    def _target(self) -> str:
        return os.path.abspath(os.path.join(FILE_PATHS["log_dir"], self.file_name))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            path = self._target()
            if self._file_handler is None or path != self._path:
                if self._file_handler is not None:
                    self._file_handler.close()
                    self._file_handler = None
                os.makedirs(os.path.dirname(path), exist_ok=True)
                self._file_handler = logging.FileHandler(path, encoding="utf-8")
                self._file_handler.setFormatter(self.formatter)
                self._path = path
            self._file_handler.emit(record)
        except Exception:
            self.handleError(record)


def _build_logger(name: str, file_name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(_RoutingHandler(file_name))
    return logger


_operation_logger = _build_logger("library.operation", "operation.log")
_system_logger = _build_logger("library.system", "system.log")


def log_operation(operation: str, user, content: str) -> None:
    """Record a business operation (login, borrowing, data modification, ...).

    Key operations are written to operation.log and also to system.log, which
    the PRD defines as the audit trail for all key operations and exceptions.
    """
    try:
        message = "user=%s | operation=%s | %s"
        args = (user or "anonymous", operation, content)
        _operation_logger.info(message, *args)
        _system_logger.info(message, *args)
    except Exception:  # logging must never break the program
        pass


def log_system_event(event: str, content: str) -> None:
    """Record a system-level event (startup, shutdown, backups, ...)."""
    try:
        _system_logger.info("event=%s | %s", event, content)
    except Exception:
        pass


def log_error(operation: str, content: str) -> None:
    """Record an error or exception."""
    try:
        _system_logger.error("operation=%s | error=%s", operation, content)
    except Exception:
        pass
