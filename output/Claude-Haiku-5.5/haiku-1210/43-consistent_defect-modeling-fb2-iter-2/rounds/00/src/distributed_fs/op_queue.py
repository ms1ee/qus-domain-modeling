"""Per-file operation queue records stored as JSON files in temp/."""
import hashlib
import os
import re
import time
import uuid

from distributed_fs.jsonstore import update_json
from distributed_fs.paths import TEMP_DIR

OPERATION_TIMEOUT_SECONDS = 60
MAX_QUEUE_ENTRIES = 100


class OperationQueue:
    def __init__(self, identifier):
        self.identifier = identifier
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", identifier)[:80]
        digest = hashlib.sha1(identifier.encode("utf-8")).hexdigest()[:12]
        self.path = os.path.join(TEMP_DIR, f"queue_{safe}_{digest}.queue")
        self.lock_name = f"queue_{identifier}"

    def enqueue(self, client_id, operation):
        entry_id = uuid.uuid4().hex
        now = time.time()
        entry = {
            "entry_id": entry_id,
            "client_id": client_id,
            "request_timestamp": now,
            "requested_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "operation": operation,
            "status": "pending",
        }

        def mutate(data):
            data["file"] = self.identifier
            entries = data.setdefault("entries", [])
            for existing in entries:
                if (existing.get("status") == "pending"
                        and now - existing.get("request_timestamp", now) > OPERATION_TIMEOUT_SECONDS):
                    existing["status"] = "timeout"
            entries.append(entry)
            del entries[:-MAX_QUEUE_ENTRIES]
            return entry_id

        return update_json(self.path, self.lock_name,
                           {"file": self.identifier, "entries": []}, mutate)

    def complete(self, entry_id, status):
        def mutate(data):
            for entry in data.get("entries", []):
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            return True

        update_json(self.path, self.lock_name,
                    {"file": self.identifier, "entries": []}, mutate)
