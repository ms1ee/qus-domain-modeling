"""Operation queue files kept in temp/ (one JSON file per operation)."""

import os
import time

from distributed_fs.common import TEMP_DIR, now_iso, write_json_atomic


class QueuedOperation:
    """Context manager that records an operation request in temp/.

    The queue file is written when the operation starts and updated with its
    final status when it finishes. The file stays in temp/ afterwards.
    """

    def __init__(self, client_id, operation_type, username, target):
        self.client_id = client_id
        self.operation_type = operation_type
        self.username = username
        self.target = target
        self.path = None
        self.record = None

    def __enter__(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        self.path = os.path.join(
            TEMP_DIR, f"queue_{time.time_ns()}_{self.client_id}_{self.operation_type}.json")
        self.record = {
            "client_id": self.client_id,
            "request_timestamp": now_iso(),
            "timestamp_epoch": time.time(),
            "operation_type": self.operation_type,
            "username": self.username,
            "target_file": self.target,
            "status": "queued",
        }
        write_json_atomic(self.path, self.record)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.record["status"] = "completed" if exc_type is None else "failed"
        if exc is not None:
            self.record["error"] = str(exc)
        self.record["finished_at"] = now_iso()
        try:
            write_json_atomic(self.path, self.record)
        except OSError:
            pass
        return False
