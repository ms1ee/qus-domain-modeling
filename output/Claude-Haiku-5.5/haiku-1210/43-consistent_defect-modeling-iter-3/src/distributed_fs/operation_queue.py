"""Per-file operation queue records stored in temp/queue_<file_id>.json."""

import os
import uuid
from datetime import datetime

from distributed_fs.json_store import LockedJsonFile
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_ENTRIES = 100


class OperationQueue:
    """Records requests (client ID, timestamp, operation, status) for one file.

    Queue files remain in temp/ after the operation completes.
    """

    def __init__(self, file_id, stale_seconds=30.0):
        self.file_id = file_id
        self.path = os.path.join(TEMP_DIR, f"queue_{file_id}.json")
        self._store = LockedJsonFile(
            self.path,
            os.path.join(TEMP_DIR, f"queue_{file_id}.lock"),
            stale_seconds=stale_seconds,
            wait_seconds=5.0,
        )

    def enqueue(self, client_id, operation):
        entry_id = uuid.uuid4().hex
        entry = {
            "id": entry_id,
            "client_id": client_id,
            "request_timestamp": datetime.now().isoformat(timespec="seconds"),
            "operation": operation,
            "file_id": self.file_id,
            "status": "queued",
        }

        def mutate(data):
            entries = data.setdefault("entries", [])
            entries.append(entry)
            del entries[:-MAX_QUEUE_ENTRIES]

        self._store.update(mutate, {"entries": []})
        return entry_id

    def set_status(self, entry_id, status):
        def mutate(data):
            for entry in data.setdefault("entries", []):
                if entry.get("id") == entry_id:
                    entry["status"] = status
                    entry["finished_timestamp"] = datetime.now().isoformat(timespec="seconds")
                    break

        self._store.update(mutate, {"entries": []})
