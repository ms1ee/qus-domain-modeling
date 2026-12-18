"""Operation log writer (logs/operations.log)."""

import os
import time

from distributed_fs import config


def _clean(value):
    return str(value if value not in (None, "") else "-").replace("\n", " ").replace("|", "/")


def log_operation(user_id, client_id, operation, target, permission, result):
    """Append one audit line describing an operation."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | client={_clean(client_id)} | "
        f"operation={_clean(operation)} | target={_clean(target)} | "
        f"permission={_clean(permission)} | result={_clean(result)}\n"
    )
    try:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with open(config.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass
