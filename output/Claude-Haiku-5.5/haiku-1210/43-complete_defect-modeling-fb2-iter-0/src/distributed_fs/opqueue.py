"""Operation queue temporary files stored in temp/ (queue_*.json).

Files remain in temp/ after the operation completes.
"""
import os
import re
import time

from distributed_fs.config import QUEUE_DIR
from distributed_fs.fsutil import now_iso, read_json, write_json_atomic

QUEUE_PREFIX = "queue_"
_SAFE = re.compile(r"[^A-Za-z0-9_-]")


class OperationQueue:
    def __init__(self, directory=QUEUE_DIR):
        self.directory = directory
        os.makedirs(directory, exist_ok=True)

    def enqueue(self, client_id, operation_type, target_file):
        os.makedirs(self.directory, exist_ok=True)
        stamp = time.time_ns()
        name = (
            f"{QUEUE_PREFIX}{stamp}_{_SAFE.sub('_', client_id)}_"
            f"{_SAFE.sub('_', operation_type)}.json"
        )
        path = os.path.join(self.directory, name)
        timestamp = now_iso()
        write_json_atomic(path, {
            "client_id": client_id,
            "timestamp": timestamp,
            "request_timestamp": timestamp,
            "request_time_ns": stamp,
            "operation_type": operation_type,
            "target_file": target_file,
            "status": "PENDING",
            "message": "",
        })
        return path

    def complete(self, path, status, message=""):
        entry = read_json(path, None)
        if not isinstance(entry, dict):
            return
        entry["status"] = status
        entry["message"] = message
        entry["completed_at"] = now_iso()
        write_json_atomic(path, entry)

    def entries(self):
        if not os.path.isdir(self.directory):
            return []
        items = []
        for name in os.listdir(self.directory):
            if name.startswith(QUEUE_PREFIX) and name.endswith(".json"):
                entry = read_json(os.path.join(self.directory, name), None)
                if isinstance(entry, dict):
                    items.append(entry)
        return sorted(items, key=lambda e: e.get("request_time_ns", 0))
