"""Operation queue files kept in temp/ (they remain after completion)."""
import datetime
import os
import time

from distributed_fs.config import load_json, save_json
from distributed_fs.paths import QUEUE_DIR


def submit_operation(client_id, operation_type, target_file):
    os.makedirs(QUEUE_DIR, exist_ok=True)
    safe_client = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in client_id)
    stamp = time.time_ns()
    path = os.path.join(QUEUE_DIR,
                        f"queue_{safe_client}_{stamp}_{operation_type.lower()}.json")
    save_json(path, {
        "clientId": client_id,
        "requestTimestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
        "operationType": operation_type,
        "targetFile": target_file,
        "status": "PENDING",
    })
    return path


def complete_operation(path, status):
    record = load_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["status"] = status
    record["completedAt"] = datetime.datetime.now().isoformat(timespec="milliseconds")
    save_json(path, record)
