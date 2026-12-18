"""Operation queue records stored as JSON files in temp/.

Files are kept after the operation completes.
"""
import datetime
import os
import time

from distributed_fs.json_store import read_json, write_json


class OperationQueue:
    def __init__(self, temp_dir):
        self.temp_dir = temp_dir

    def enqueue(self, client_id, operation_type, request):
        """Create a queue file for a new request and return its path."""
        timestamp = datetime.datetime.now().isoformat(timespec="milliseconds")
        name = f"queue_{time.time_ns()}_{client_id}_{operation_type}.json"
        path = os.path.join(self.temp_dir, name)
        write_json(path, {
            "queue_file": name,
            "client_id": client_id,
            "request_timestamp": timestamp,
            "operation_type": operation_type,
            "request": request,
            "status": "PENDING",
            "response": None,
        })
        return path

    def complete(self, path, status_code, message, data=None):
        """Store the response of a request in its queue file."""
        entry = read_json(path, {})
        entry["status"] = "COMPLETED" if status_code < 400 else "FAILED"
        entry["response"] = {"status_code": status_code, "message": message, "data": data}
        entry["completed_at"] = datetime.datetime.now().isoformat(timespec="milliseconds")
        write_json(path, entry)
