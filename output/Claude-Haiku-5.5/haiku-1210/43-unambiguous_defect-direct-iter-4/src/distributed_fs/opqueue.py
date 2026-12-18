"""Operation queue records kept as JSON files in temp/."""

import os
import time

from distributed_fs.config import TEMP_DIR
from distributed_fs.jsonstore import read_json, write_json_atomic


class OperationQueue:
    """Each mutating operation gets a request file in temp/ that is kept after completion."""

    def enqueue(self, client_id, username, operation, target):
        name = "queue_%s_%d_%s.json" % (client_id, time.time_ns(), operation.lower())
        path = os.path.join(TEMP_DIR, name)
        record = {
            "client_id": client_id,
            "username": username,
            "operation": operation,
            "target": target,
            "request_timestamp": time.time(),
            "status": "PENDING",
            "message": "",
        }
        write_json_atomic(path, record)
        return path

    def complete(self, path, status, message=""):
        record = read_json(path, {})
        if not isinstance(record, dict):
            record = {}
        record.update(
            status=status,
            message=message,
            completed_timestamp=time.time(),
        )
        write_json_atomic(path, record)
