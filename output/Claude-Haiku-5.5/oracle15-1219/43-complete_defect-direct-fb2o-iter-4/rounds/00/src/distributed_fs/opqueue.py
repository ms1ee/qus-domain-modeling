"""Operation queue records kept as JSON files in temp/.

Each operation writes a request record (client ID, timestamp, operation,
target) and updates its status when it finishes. Records stay in temp/.
"""
import os
import time
import uuid

from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.paths import TEMP_DIR


class OperationQueue:
    @staticmethod
    def enqueue(client_id, operation, target):
        ts = time.time()
        name = f"queue_{client_id}_{int(ts * 1000000)}_{uuid.uuid4().hex[:8]}.json"
        path = os.path.join(TEMP_DIR, name)
        save_json(path, {
            "client_id": client_id,
            "request_timestamp": ts,
            "operation": operation,
            "target": target,
            "status": "PENDING",
        })
        return path

    @staticmethod
    def complete(path, status):
        record = load_json(path, None)
        if not isinstance(record, dict):
            return
        record["status"] = status
        record["completed_timestamp"] = time.time()
        save_json(path, record)
