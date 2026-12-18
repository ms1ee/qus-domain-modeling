"""Operation queue: one JSON request/response file per operation in temp/."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.fileutil import write_json_atomic


class OperationQueue:
    def __init__(self, client_id):
        self.client_id = client_id

    def submit(self, operation, user, target, params=None):
        request_id = f"op_{time.time_ns()}_{self.client_id}_{uuid.uuid4().hex[:6]}"
        path = os.path.join(paths.TEMP_DIR, request_id + ".json")
        record = {
            "request_id": request_id,
            "client_id": self.client_id,
            "timestamp": time.time(),
            "operation": operation,
            "user": user,
            "target": target,
            "params": params or {},
            "status": "pending",
            "response": None,
        }
        write_json_atomic(path, record)
        return path, record

    def complete(self, path, record, status_code, message, data=None):
        code = int(status_code)
        record["status"] = "completed" if code < 400 else "failed"
        record["response"] = {"status_code": code, "message": str(message), "data": data}
        try:
            write_json_atomic(path, record)
        except OSError:
            pass
