"""Operation queue request files kept in temp/."""
import os
import time
import uuid

from distributed_fs.paths import TEMP_DIR
from distributed_fs.settings import read_json, write_json_atomic


class OperationQueue:
    """Each modifying operation writes a request file to temp/ and updates
    its status when finished. Files remain in temp/ after completion."""

    def enqueue(self, client_id, user, operation, target):
        now = time.time()
        request_id = uuid.uuid4().hex[:12]
        path = os.path.join(
            TEMP_DIR,
            f"op_{int(now * 1000)}_client{client_id}_{operation}_{request_id}.json",
        )
        record = {
            "request_id": request_id,
            "client_id": client_id,
            "user": user,
            "operation": operation,
            "target": target,
            "timestamp": now,
            "status": "pending",
        }
        write_json_atomic(path, record)
        return path

    def complete(self, path, status):
        record = read_json(path, None)
        if not isinstance(record, dict):
            return
        record["status"] = status
        record["finished"] = time.time()
        write_json_atomic(path, record)
