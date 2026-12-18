"""Operation queue files kept in temp/ (they remain after completion)."""
import datetime
import os
import time

from distributed_fs.config import load_json, save_json
from distributed_fs.paths import TEMP_DIR


def _now_text():
    return datetime.datetime.now().isoformat(timespec="milliseconds")


def submit_operation(client_id, operation_type, target_file):
    """Create an operation queue file in temp/ and return its path."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    safe_client = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in client_id)
    stamp = time.time_ns()
    path = os.path.join(TEMP_DIR,
                        f"queue_{safe_client}_{stamp}_{operation_type.lower()}.json")
    timestamp = _now_text()
    save_json(path, {
        "clientId": client_id,
        "client_id": client_id,
        "requestTimestamp": timestamp,
        "request_timestamp": timestamp,
        "operationType": operation_type,
        "operation_type": operation_type,
        "targetFile": target_file,
        "target_file": target_file,
        "status": "PENDING",
    })
    return path


def complete_operation(path, status):
    """Mark an existing queue file as finished; the file is kept in temp/."""
    record = load_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["status"] = status
    record["completedAt"] = _now_text()
    record["completed_at"] = record["completedAt"]
    save_json(path, record)
