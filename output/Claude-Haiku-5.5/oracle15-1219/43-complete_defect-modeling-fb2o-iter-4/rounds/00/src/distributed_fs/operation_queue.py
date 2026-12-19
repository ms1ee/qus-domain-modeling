"""Operation queue kept as JSON files in temp/queue/.

Each entry records client ID, request timestamp, operation type and target.
Entries remain in temp/ after the operation completes.
"""
import os
import time
import uuid

from distributed_fs import config, paths


class OperationQueue:
    def __init__(self, directory=paths.QUEUE_DIR):
        self.directory = directory

    def enqueue(self, client_id, user_id, operation_type, target_file):
        os.makedirs(self.directory, exist_ok=True)
        request_id = uuid.uuid4().hex
        entry = {
            "request_id": request_id,
            "client_id": client_id,
            "user_id": user_id,
            "request_timestamp": time.time(),
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation_type": operation_type,
            "target_file": target_file,
            "status": "queued",
            "message": "",
        }
        file_name = f"{time.time_ns()}_{client_id}_{request_id}.json"
        path = os.path.join(self.directory, file_name)
        config.write_json(path, entry)
        return path

    def complete(self, path, status, message=""):
        entry = config.read_json(path, None)
        if not isinstance(entry, dict):
            return
        entry["status"] = status
        entry["message"] = message
        entry["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        config.write_json(path, entry)
