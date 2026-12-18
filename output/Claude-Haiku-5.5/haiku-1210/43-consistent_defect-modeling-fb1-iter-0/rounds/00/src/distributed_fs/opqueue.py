"""Operation queue files in temp/ (queue_<file_id>.json).

Each mutating operation on a file appends an entry recording the client ID,
request timestamp, operation type and status. The queue files remain in temp/
after the operations complete.
"""

import os
import time
import uuid
from datetime import datetime

from distributed_fs.config import QUEUE_PREFIX, TEMP_DIR
from distributed_fs.jsonio import read_json, write_json


class OperationQueue:
    MAX_ENTRIES = 100

    def path_for(self, file_id):
        return os.path.join(TEMP_DIR, f"{QUEUE_PREFIX}{file_id}.json")

    def _load(self, file_id):
        data = read_json(self.path_for(file_id), {"file": file_id, "entries": []})
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"file": file_id, "entries": []}
        return data

    def enqueue(self, file_id, client_id, operation):
        """Append a pending operation entry and return its entry id."""
        data = self._load(file_id)
        entry_id = uuid.uuid4().hex
        data["entries"].append(
            {
                "entry_id": entry_id,
                "client_id": client_id,
                "request_timestamp": datetime.now().isoformat(timespec="milliseconds"),
                "request_time": time.time(),
                "operation": operation,
                "status": "pending",
            }
        )
        data["entries"] = data["entries"][-self.MAX_ENTRIES:]
        write_json(self.path_for(file_id), data)
        return entry_id

    def complete(self, file_id, entry_id, status):
        """Mark an entry as completed with the given status."""
        data = self._load(file_id)
        for entry in data["entries"]:
            if entry.get("entry_id") == entry_id:
                entry["status"] = status
                entry["completed_at"] = datetime.now().isoformat(timespec="milliseconds")
        write_json(self.path_for(file_id), data)
