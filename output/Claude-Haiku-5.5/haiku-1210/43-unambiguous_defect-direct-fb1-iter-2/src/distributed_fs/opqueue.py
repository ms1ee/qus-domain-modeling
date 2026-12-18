"""Operation queue files kept in temp/ (they remain after the operation completes)."""
import os
import time
import uuid

from distributed_fs.fileio import write_json_atomic
from distributed_fs.paths import TEMP_DIR


class OperationQueue:
    """Records one queued operation: client ID, request time, operation type, status."""

    def __init__(self, path, record):
        self.path = path
        self.record = record

    @classmethod
    def create(cls, username, operation, target):
        request_ns = time.time_ns()
        client_id = f"client_{os.getpid()}"
        name = f"queue_{request_ns:020d}_{client_id}_{operation}_{uuid.uuid4().hex[:8]}.json"
        record = {
            "queue_file": name,
            "client_id": client_id,
            "username": username,
            "request_timestamp": request_ns,
            "request_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "target": target,
            "status": "pending",
            "detail": "",
        }
        path = os.path.join(TEMP_DIR, name)
        try:
            write_json_atomic(path, record)
        except OSError:
            pass
        return cls(path, record)

    def finish(self, status, detail=""):
        self.record["status"] = status
        self.record["detail"] = detail
        self.record["finished_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            write_json_atomic(self.path, self.record)
        except OSError:
            pass
