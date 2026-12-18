"""Operation logging to logs/operations.log."""
import datetime
import os

from distributed_fs.config import LOGS_DIR, LOG_FILE

LOGIN_SUCCESS = "LOGIN_SUCCESS"
LOGIN_FAILED = "LOGIN_FAILED"
LOGOUT = "LOGOUT"
CREATE_FILE = "CREATE_FILE"
READ_FILE = "READ_FILE"
WRITE_FILE = "WRITE_FILE"
DELETE_FILE = "DELETE_FILE"
CACHE_HIT = "CACHE_HIT"
PERMISSION_CHECK = "PERMISSION_CHECK"


def log_operation(user_id, operation, target, result, detail=""):
    """Append one line to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    detail_text = str(detail).replace("\n", " ") if detail else "-"
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={detail_text}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)


def log_permission_check(user_id, operation, target, level, allowed):
    """Record a permission verification with its outcome."""
    log_operation(
        user_id,
        PERMISSION_CHECK,
        target,
        "GRANTED" if allowed else "DENIED",
        f"requested={operation} permission={level or 'none'}",
    )
