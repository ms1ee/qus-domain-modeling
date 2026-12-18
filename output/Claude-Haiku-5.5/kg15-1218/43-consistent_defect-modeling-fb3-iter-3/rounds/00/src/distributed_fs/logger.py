import os
import time

from distributed_fs import config


def log_event(user_id, operation, target, result, detail=""):
    """Append one entry to logs/system.log and logs/operations.log."""
    line = (
        f"{time.strftime('%Y-%m-%d %H:%M:%S')} | user={user_id or '-'} | "
        f"op={operation} | target={target or '-'} | result={result}"
    )
    if detail:
        line += f" | {detail}"
    try:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        for path in (config.SYSTEM_LOG_FILE, config.OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except OSError:
        pass
