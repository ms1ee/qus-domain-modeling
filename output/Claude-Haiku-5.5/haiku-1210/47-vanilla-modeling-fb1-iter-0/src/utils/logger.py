"""Logging and auditing. Messages are written to logs/system.log and key
operations are additionally stored in the system_log table."""
import logging
import os
import sqlite3
import sys
import threading

from config.settings import DB_FILE, LOG_DIR, LOG_FILE

_logger = None
_lock = threading.Lock()


def _get_logger() -> logging.Logger:
    global _logger
    with _lock:
        if _logger is None:
            logger = logging.getLogger("library_system")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                os.makedirs(LOG_DIR, exist_ok=True)
                handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
                logger.addHandler(handler)
            except OSError as exc:
                print(f"Warning: log file unavailable ({exc.strerror or exc}).", file=sys.stderr)
            _logger = logger
        return _logger


def _store_to_db(operation_type: str, content: str, student_id) -> None:
    """Best-effort insert into system_log. Never raises."""
    module = sys.modules.get("utils.database")
    db_path = getattr(getattr(module, "db_manager", None), "db_path", None) or DB_FILE
    try:
        conn = sqlite3.connect(db_path, timeout=2)
        try:
            conn.execute(
                "INSERT INTO system_log (OperationType, OperationContent, StudentId) VALUES (?, ?, ?)",
                (str(operation_type)[:40], str(content or "")[:500], student_id),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def log_operation(operation: str, user, content) -> None:
    """Record a user operation (login, borrow, data modification, ...)."""
    _get_logger().info(f"OPERATION | {operation} | user={user or '-'} | {content}")
    _store_to_db(operation, str(content), user)


def log_system_event(event: str, content) -> None:
    """Record a system-level event (startup, backup, initialization, ...)."""
    _get_logger().info(f"SYSTEM | {event} | {content}")
    _store_to_db(event, str(content), None)


def log_error(operation: str, content) -> None:
    """Record an exception or failure. Errors are written to the log file only."""
    _get_logger().error(f"ERROR | {operation} | {content}")


def read_recent_logs(limit: int = 30):
    """Return the last `limit` log lines, [] if empty, or None if unreadable."""
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        return lines[-limit:]
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        log_error("READ_LOG", str(exc))
        return None
