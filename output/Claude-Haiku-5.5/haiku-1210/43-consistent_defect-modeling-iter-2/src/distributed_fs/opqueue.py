"""Operation queue files kept in temp/ as queue_<file_id>.json.

Queue files remain in temp/ after the operation completes.
"""
import os
import time
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR

MAX_ENTRIES = 100


def queue_file_path(file_id):
    return os.path.join(TEMP_DIR, "queue_%s.json" % file_id)


class OperationQueue:
    """Records write-type operations per file."""

    def submit(self, file_id, client_id, operation):
        """Append a pending entry and return its entry id."""
        entry_id = uuid.uuid4().hex
        entry = {
            "entry_id": entry_id,
            "client_id": client_id,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "status": "pending",
        }
        self._update(file_id, lambda entries: entries.append(entry))
        return entry_id

    def complete(self, file_id, entry_id, status="done"):
        def mark(entries):
            for entry in entries:
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["completed"] = time.strftime("%Y-%m-%d %H:%M:%S")

        self._update(file_id, mark)

    def _update(self, file_id, mutate):
        lock = FileLock("queue_" + file_id, 60)
        if not lock.try_acquire(wait_seconds=5):
            raise DFSError("Operation queue is busy, please retry later.")
        try:
            path = queue_file_path(file_id)
            data = read_json(path, {})
            entries = data.get("entries", []) if isinstance(data, dict) else []
            if not isinstance(entries, list):
                entries = []
            mutate(entries)
            write_json(path, {"file": file_id, "entries": entries[-MAX_ENTRIES:]})
        finally:
            lock.release()
