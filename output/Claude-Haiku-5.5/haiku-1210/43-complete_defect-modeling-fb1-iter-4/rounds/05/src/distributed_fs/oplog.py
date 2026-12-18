"""Operation log written to logs/operations.log."""
import os
import time

from distributed_fs import paths


def log_operation(user_id, operation_type, target_file, permission_level,
                  verification_result, result):
    """Append one entry describing an operation to the operation log."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"user={user_id or '-'}",
        f"op={operation_type or '-'}",
        f"target={target_file or '-'}",
        f"permission={permission_level or '-'}",
        f"verification={verification_result or '-'}",
        f"result={result or '-'}",
    ]
    with open(paths.OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(" | ".join(fields) + "\n")
