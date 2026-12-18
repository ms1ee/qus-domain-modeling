"""Operation log writer: appends entries to logs/operations.log."""

import os
import threading

from distributed_fs import layout

_LOCK = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation_type, target_file="-", result="-",
                  permission_level="-", verification_result="-"):
    line = (
        f"{layout.now_iso()} | user={_clean(user_id)} | operation={_clean(operation_type)} | "
        f"target={_clean(target_file)} | result={_clean(result)} | "
        f"permission={_clean(permission_level)} | verification={_clean(verification_result)}\n"
    )
    os.makedirs(layout.LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(layout.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
