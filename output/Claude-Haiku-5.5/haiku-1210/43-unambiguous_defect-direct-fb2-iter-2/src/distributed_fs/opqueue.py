"""Operation queue files kept in temp/ for ordering and auditing write-type operations."""
import os
import re
import time

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR


class OperationQueue:
    """Creates queue records named queue_<timestamp>_<client>_<operation>.json."""

    def __init__(self, client_id):
        self.client_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(client_id))

    def enqueue(self, operation, target, user):
        timestamp = time.time()
        name = f"queue_{time.time_ns()}_{self.client_id}_{operation}.json"
        path = os.path.join(TEMP_DIR, name)
        write_json(path, {
            "client_id": self.client_id,
            "request_timestamp": timestamp,
            "operation": operation,
            "target": target,
            "user": user,
            "status": "pending",
        })
        return path

    def set_status(self, path, status):
        record = read_json(path, None)
        if isinstance(record, dict):
            record["status"] = status
            record["finished_timestamp"] = time.time()
            write_json(path, record)
