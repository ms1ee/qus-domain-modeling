"""Operation queue records stored as JSON files in temp/.

Each operation writes a request record (client ID, request timestamp, operation
type, target). The record is updated with its outcome and stays in temp/.
"""
import os
import time

from distributed_fs.common import now_iso, read_json, safe_resource_name, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, operation, target):
    os.makedirs(TEMP_DIR, exist_ok=True)
    path = os.path.join(
        TEMP_DIR, f"op_{time.time_ns()}_{safe_resource_name(client_id)}.json"
    )
    write_json(path, {
        "client_id": client_id,
        "request_timestamp": now_iso(),
        "operation": operation,
        "target": target,
        "status": "PENDING",
    })
    return path


def complete(path, status):
    record = read_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["status"] = status
    record["completed_at"] = now_iso()
    write_json(path, record)
