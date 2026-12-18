"""Operation queue files in temp/. Each operation writes a record that remains after completion."""

import os
import time
import uuid

from distributed_fs import settings
from distributed_fs.settings import read_json, write_json


class OperationQueue:
    def __init__(self, directory=None):
        self.directory = directory or settings.TEMP_DIR

    def enqueue(self, client_id, username, operation, target):
        """Create a pending queue record and return its path."""
        os.makedirs(self.directory, exist_ok=True)
        now = time.time()
        entry_id = f"{int(now * 1000)}_{client_id}_{uuid.uuid4().hex[:8]}"
        path = os.path.join(self.directory, f"queue_{entry_id}.json")
        record = {
            "entry_id": entry_id,
            "client_id": client_id,
            "username": username,
            "operation": operation,
            "target": target,
            "timestamp": now,
            "status": "pending",
            "message": "",
        }
        write_json(path, record)
        return path

    def mark(self, path, status, message=""):
        record = read_json(path, {})
        record["status"] = status
        record["message"] = message
        record["finished"] = time.time()
        write_json(path, record)
