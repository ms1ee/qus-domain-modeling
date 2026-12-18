"""Operation queue files in temp/queue_<filename>.json.

Each entry records client ID, request timestamp, operation type and status.
Queue files are kept after operations complete.
"""
import os
import time
import uuid

from distributed_fs.fileio import update_json
from distributed_fs.paths import TEMP_DIR, safe_name

MAX_QUEUE_HISTORY = 50


class OperationQueue:
    def __init__(self, file_id):
        self.file_id = file_id
        self.path = os.path.join(TEMP_DIR, f"queue_{safe_name(file_id)}.json")
        self.lock_name = f"queue_{file_id}"

    def enqueue(self, client_id, operation_type):
        """Append a waiting entry and return its entry_id."""
        now = time.time()
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": client_id,
            "request_timestamp": now,
            "requested_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "operation_type": operation_type,
            "file": self.file_id,
            "status": "waiting",
        }

        def mutate(data):
            entries = data.setdefault("entries", [])
            entries.append(entry)
            del entries[:-MAX_QUEUE_HISTORY]

        update_json(self.path, self.lock_name, {"entries": []}, mutate)
        return entry["entry_id"]

    def set_status(self, entry_id, status):
        """Update the status of an entry (waiting, running, done, failed, rejected)."""
        def mutate(data):
            for entry in data.setdefault("entries", []):
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["updated_at"] = time.time()
                    break

        update_json(self.path, self.lock_name, {"entries": []}, mutate)
