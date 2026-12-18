"""Operation queue records kept as temporary JSON files directly in temp/.

Each file is named queue_<timestamp>_<client>_<operation>_<id>.json and records
the client ID, request timestamp, operation type and target file. Entries stay
in temp/ after the operation completes; their status field is updated.
"""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json_atomic


class OperationQueue:
    def enqueue(self, client_id, username, operation, target):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        name = "queue_{}_{}_{}_{}.json".format(time.time_ns(), client_id, operation,
                                               uuid.uuid4().hex[:8])
        path = os.path.join(paths.TEMP_DIR, name)
        entry = {
            "queue_id": name,
            "client_id": client_id,
            "username": username,
            "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation_type": operation,
            "target_file": target,
            "status": "queued",
        }
        write_json_atomic(path, entry)
        return path

    def finish(self, path, status, message=""):
        entry = read_json(path, None)
        if not isinstance(entry, dict):
            return
        entry["status"] = status
        entry["message"] = message
        entry["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        write_json_atomic(path, entry)
