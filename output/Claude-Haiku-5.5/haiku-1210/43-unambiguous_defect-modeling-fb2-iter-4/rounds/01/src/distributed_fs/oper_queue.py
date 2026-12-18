"""Operation queue files kept in temp/. They remain there after the operation completes."""
import os
import time

from distributed_fs.fileio import read_json, write_json
from distributed_fs.paths import TEMP_DIR
from distributed_fs.protocol import now_iso


class OperationQueue:
    def __init__(self, directory=TEMP_DIR):
        self.directory = directory

    def enqueue(self, request):
        """Write a queue file (queue_<timestamp>_<client>_<operation>_<id>.json) in temp/."""
        os.makedirs(self.directory, exist_ok=True)
        name = (f"queue_{time.time_ns()}_{request.client_id}_"
                f"{request.operation_type}_{request.request_id[:8]}.json")
        path = os.path.join(self.directory, name)
        entry = {
            "queue_file": name,
            "client_id": request.client_id,
            "client": request.client_id,
            "timestamp": request.timestamp,
            "request_timestamp": now_iso(),
            "operation_type": request.operation_type,
            "operation": request.operation_type,
            "target_file": request.target_file,
            "user_identity": request.user_identity,
            "status": "queued",
            "request": request.to_dict(),
        }
        write_json(path, entry)
        return path

    def complete(self, path, response):
        entry = read_json(path, {})
        if not isinstance(entry, dict):
            entry = {}
        entry["status"] = "completed" if response.ok else "failed"
        entry["response"] = response.to_dict()
        entry["completed_at"] = now_iso()
        write_json(path, entry)
