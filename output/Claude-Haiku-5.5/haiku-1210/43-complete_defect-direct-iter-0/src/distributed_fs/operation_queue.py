"""Operation queue records kept as temporary files in temp/."""

import os
import time
import uuid

from distributed_fs.settings import TEMP_DIR, read_json, write_json


class OperationQueue:
    def enqueue(self, client_id, operation, target):
        """Create a queue record (client ID, timestamp, operation, target) and return its path."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        name = f"queue_{time.time_ns()}_{client_id}_{operation}_{uuid.uuid4().hex[:6]}.json"
        path = os.path.join(TEMP_DIR, name)
        record = {
            "client_id": str(client_id),
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "pending",
        }
        write_json(path, record)
        return path

    def complete(self, path, status="done"):
        """Update a queue record's status. The file stays in temp/."""
        record = read_json(path, None)
        if isinstance(record, dict):
            record["status"] = status
            record["completed_at"] = time.time()
            write_json(path, record)
