"""Operation audit log written to logs/operations.log."""
import os
from datetime import datetime

from distributed_fs import paths


def log_operation(user_id, operation, target="-", result="-", permission="-", details=""):
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clean_details = str(details).replace("\n", " ").replace("\r", " ")
    fields = [
        timestamp,
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
        f"details={clean_details}",
    ]
    with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(" | ".join(fields) + "\n")
