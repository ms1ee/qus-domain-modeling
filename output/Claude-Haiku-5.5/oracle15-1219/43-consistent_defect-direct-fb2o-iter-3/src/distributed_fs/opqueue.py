"""Operation queue files kept in temp/ (queue_<filename>.json)."""

import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.util import load_json, save_json


class OperationQueue:
    MAX_ENTRIES = 100

    def __init__(self, temp_dir=None):
        self.temp_dir = temp_dir or paths.TEMP_DIR

    def path_for(self, key):
        return os.path.join(self.temp_dir, f"queue_{key}.json")

    def record(self, key, client_id, username, operation):
        """Append a queue entry for an operation and return its ID."""
        path = self.path_for(key)
        entries = load_json(path, [])
        entry_id = uuid.uuid4().hex
        entries.append(
            {
                "id": entry_id,
                "client_id": client_id,
                "user": username,
                "operation": operation,
                "timestamp": time.time(),
                "status": "RUNNING",
            }
        )
        save_json(path, entries[-self.MAX_ENTRIES:])
        return entry_id

    def complete(self, key, entry_id, status):
        path = self.path_for(key)
        entries = load_json(path, [])
        for entry in entries:
            if entry.get("id") == entry_id:
                entry["status"] = status
                entry["finished"] = time.time()
        save_json(path, entries)
