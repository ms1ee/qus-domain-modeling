"""Operation logging to logs/system.log."""
import os
import time

from distributed_fs import paths

LOG_FILE_NAME = "system.log"


def log_file_path():
    return os.path.join(paths.LOGS_DIR, LOG_FILE_NAME)


def log_operation(user_id, operation, target="-", permission="-", result="-"):
    """Append one entry: time, user ID, operation type, target file, permission, result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target} | permission={permission} | result={result}\n"
    )
    try:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with open(log_file_path(), "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass
