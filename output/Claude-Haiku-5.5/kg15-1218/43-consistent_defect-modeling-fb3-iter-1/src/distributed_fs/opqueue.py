"""Per-file operation queue records stored as JSON in temp/."""

import datetime
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, load_json, save_json
from distributed_fs.locking import FileLock


class OperationQueue:
    """Records operations on each file in temp/queue_<file_id>.json.

    Queue files are kept after operations complete; entries are marked done.
    """

    MAX_ENTRIES = 100

    def __init__(self, timeout=60.0):
        self.timeout = float(timeout)

    def _path(self, file_id):
        return os.path.join(TEMP_DIR, f"queue_{file_id}.json")

    def _lock(self, file_id):
        return FileLock(os.path.join(TEMP_DIR, f"queue_{file_id}.lock"),
                        timeout=self.timeout, wait=5.0)

    def _load(self, file_id):
        data = load_json(self._path(file_id), [])
        return data if isinstance(data, list) else []

    def add(self, file_id, client_id, operation):
        """Append a pending request entry and return its entry id."""
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": client_id,
            "operation": operation,
            "request_timestamp": time.time(),
            "request_time": datetime.datetime.now().isoformat(timespec="seconds"),
            "status": "pending",
        }
        with self._lock(file_id):
            entries = self._load(file_id)
            entries.append(entry)
            save_json(self._path(file_id), entries[-self.MAX_ENTRIES:])
        return entry["entry_id"]

    def update(self, file_id, entry_id, status):
        """Update the status of an existing queue entry."""
        with self._lock(file_id):
            entries = self._load(file_id)
            for entry in entries:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
            save_json(self._path(file_id), entries[-self.MAX_ENTRIES:])
