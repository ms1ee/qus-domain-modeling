"""Operation queue files stored in temp/queue/.

Each queued operation records client ID, request timestamp, operation type
and target. Files remain in temp/ after the operation completes.
"""
import os
import time
import uuid

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import QUEUE_DIR


class OperationQueue:

    def enqueue(self, client_id, operation, target):
        os.makedirs(QUEUE_DIR, exist_ok=True)
        now = time.time()
        entry_id = uuid.uuid4().hex
        entry = {
            "entry_id": entry_id,
            "client_id": client_id,
            "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
            + f".{int((now % 1) * 1000):03d}",
            "request_epoch": now,
            "operation_type": operation,
            "target_file": target,
            "status": "PENDING",
        }
        name = f"{time.time_ns()}_{client_id}_{operation}_{entry_id[:8]}.json"
        path = os.path.join(QUEUE_DIR, name)
        write_json(path, entry)
        return path

    def complete(self, path, status, message=""):
        entry = read_json(path)
        if not isinstance(entry, dict):
            entry = {}
        entry["status"] = status
        entry["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if message:
            entry["message"] = message
        write_json(path, entry)
