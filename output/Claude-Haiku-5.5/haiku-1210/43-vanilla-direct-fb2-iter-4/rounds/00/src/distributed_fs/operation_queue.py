"""Operation queue files in temp/ (queue_<file_id>.json) for ordered operations."""

import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, lock_path
from distributed_fs.jsonstore import update_json


class OperationQueue:
    """Records each operation request and its outcome.

    Queue files stay in temp/ after the operation completes.
    """

    @staticmethod
    def queue_path(file_id):
        return os.path.join(TEMP_DIR, f"queue_{file_id}.json")

    def enqueue(self, file_id, client_id, operation):
        request_id = uuid.uuid4().hex
        entry = {
            "request_id": request_id,
            "client_id": str(client_id),
            "timestamp": time.time(),
            "operation": operation,
            "status": "QUEUED",
        }

        def mutator(data):
            data.setdefault("entries", []).append(entry)

        update_json(
            self.queue_path(file_id),
            lock_path("queue:" + file_id),
            {"file": file_id, "entries": []},
            mutator,
        )
        return request_id

    def complete(self, file_id, request_id, status):
        def mutator(data):
            for entry in data.get("entries", []):
                if entry.get("request_id") == request_id:
                    entry["status"] = status
                    entry["finished"] = time.time()
                    break

        update_json(
            self.queue_path(file_id),
            lock_path("queue:" + file_id),
            {"file": file_id, "entries": []},
            mutator,
        )
