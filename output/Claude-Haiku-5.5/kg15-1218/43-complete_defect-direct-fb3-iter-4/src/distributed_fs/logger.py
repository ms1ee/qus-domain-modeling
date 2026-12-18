"""Operation logging into logs/operations.log."""
import os
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG


def log_operation(user, client_id, operation, target="-", result="SUCCESS", **details):
    """Append one line describing an operation.

    Each line contains time, user, client ID, operation type, target file,
    result and any extra details (e.g. permission level, verification result).
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user or '-'} | client={client_id or '-'} | "
        f"op={operation} | target={target or '-'} | result={result}"
    )
    if details:
        extra = " ".join(f"{key}={value}" for key, value in details.items())
        line += f" | {extra}"
    with open(OPERATIONS_LOG, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
