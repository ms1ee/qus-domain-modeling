"""Per-file operation queue files stored in temp/ (queue_<file_id>.json)."""
import time

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FSError
from distributed_fs.locking import named_lock
from distributed_fs.utils import atomic_write_json, read_json

MAX_QUEUE_ENTRIES = 100


class OperationQueue:
    """Records requests for a file in temp/queue_<file_id>.json.

    Queue files are kept after the operation completes.
    """

    def __init__(self, file_id):
        self.file_id = file_id
        self.path = TEMP_DIR / f"queue_{file_id}.json"

    def _lock(self):
        return named_lock(f"queue_{self.file_id}", timeout=5.0)

    def _load(self):
        data = read_json(self.path, [])
        return data if isinstance(data, list) else []

    def enqueue(self, client_id, operation, user):
        with self._lock():
            entries = self._load()
            entry_id = max((e.get("id", 0) for e in entries), default=0) + 1
            entries.append({
                "id": entry_id,
                "client_id": client_id,
                "user": user,
                "operation": operation,
                "timestamp": time.time(),
                "status": "pending",
            })
            entries = entries[-MAX_QUEUE_ENTRIES:]
            atomic_write_json(self.path, entries)
        return entry_id

    def complete(self, entry_id, status):
        """Best-effort status update after the operation finished."""
        try:
            with self._lock():
                entries = self._load()
                for entry in entries:
                    if entry.get("id") == entry_id:
                        entry["status"] = status
                        entry["finished"] = time.time()
                atomic_write_json(self.path, entries)
        except FSError:
            pass
