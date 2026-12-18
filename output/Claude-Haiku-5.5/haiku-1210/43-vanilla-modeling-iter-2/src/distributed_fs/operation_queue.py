"""Per-file operation queue files stored in temp/queue_<identifier>.json."""
import os
import time
import uuid

from distributed_fs.config import read_json, update_json
from distributed_fs.paths import QUEUE_LOCK_FILE, TEMP_DIR


class OperationQueue:
    def path_for(self, identifier):
        return os.path.join(TEMP_DIR, f"queue_{identifier}.json")

    @staticmethod
    def _now():
        return time.strftime("%Y-%m-%d %H:%M:%S")

    def enqueue(self, identifier, client_id, operation_type):
        entry_id = uuid.uuid4().hex
        entry = {
            "entry_id": entry_id,
            "client_id": client_id,
            "request_timestamp": self._now(),
            "operation_type": operation_type,
            "status": "queued",
        }
        update_json(self.path_for(identifier), QUEUE_LOCK_FILE, [], lambda q: q.append(entry))
        return entry_id

    def update_status(self, identifier, entry_id, status):
        def mutator(queue):
            for entry in queue:
                if isinstance(entry, dict) and entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["updated_at"] = self._now()

        update_json(self.path_for(identifier), QUEUE_LOCK_FILE, [], mutator)

    def entries(self, identifier):
        data = read_json(self.path_for(identifier), [])
        return data if isinstance(data, list) else []
