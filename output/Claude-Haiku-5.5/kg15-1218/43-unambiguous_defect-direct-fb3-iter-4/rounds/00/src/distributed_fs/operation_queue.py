"""Operation queue files kept in temp/ (they remain after completion)."""

import os
import time
import uuid

from .config import read_json, write_json
from .paths import TEMP_DIR


class OperationQueue:
    def enqueue(self, client_id, username, operation, target):
        """Create a queue file recording client, timestamp, operation and target."""
        stamp = time.time()
        name = (
            f"queue_{int(stamp * 1000000)}_client{client_id}_"
            f"{operation.lower()}_{uuid.uuid4().hex[:8]}.json"
        )
        path = os.path.join(TEMP_DIR, name)
        try:
            write_json(path, {
                "client_id": str(client_id),
                "user": username,
                "operation": operation,
                "target": target,
                "request_time": stamp,
                "status": "pending",
            })
        except OSError:
            pass
        return path

    def update(self, path, status):
        try:
            data = read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            data["status"] = status
            data["finish_time"] = time.time()
            write_json(path, data)
        except OSError:
            pass
