"""Operation queue files kept in temp/ (they remain after completion)."""
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic


class OperationQueue:
    def __init__(self, temp_dir=TEMP_DIR):
        self.temp_dir = temp_dir

    def enqueue(self, client_id, operation, target):
        os.makedirs(self.temp_dir, exist_ok=True)
        stamp_ns = time.time_ns()
        path = os.path.join(self.temp_dir, "queue_%d_%s.json" % (stamp_ns, client_id))
        record = {
            "request_id": uuid.uuid4().hex,
            "client_id": client_id,
            "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation_type": operation,
            "target_file": target,
            "status": "queued",
        }
        write_json_atomic(path, record)
        return path

    def complete(self, path, status):
        record = read_json(path, None)
        if not isinstance(record, dict):
            return
        record["status"] = status
        record["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        write_json_atomic(path, record)
