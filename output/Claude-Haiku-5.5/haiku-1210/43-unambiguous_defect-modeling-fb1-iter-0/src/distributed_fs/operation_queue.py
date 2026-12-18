"""Operation queue records kept as JSON files in temp/."""
import os
import time

from distributed_fs.config import atomic_write_json, read_json
from distributed_fs.paths import TEMP_DIR
from distributed_fs.protocol import Response, iso_now, make_request


class OperationQueue:
    def __init__(self):
        os.makedirs(TEMP_DIR, exist_ok=True)

    def enqueue(self, client_id, operation_type, target_file, parameters=None):
        """Record a pending operation and return the queue file path."""
        request = make_request(operation_type, client_id, target_file, parameters)
        name = f"queue_{time.time_ns()}_{client_id}_{request['request_id'][:8]}.json"
        path = os.path.join(TEMP_DIR, name)
        record = {
            "client_id": client_id,
            "request_timestamp": request["timestamp"],
            "operation_type": operation_type,
            "target_file": target_file,
            "status": "pending",
            "request": request,
        }
        atomic_write_json(path, record)
        return path

    def complete(self, path, status, message=""):
        """Update a queue record with its final status. The file stays in temp/."""
        record = read_json(path, {})
        if not record:
            return
        record["status"] = status
        code = 200 if status == "completed" else 500
        record["response"] = Response(code, message).to_dict()
        record["completed_time"] = iso_now()
        atomic_write_json(path, record)
