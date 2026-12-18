"""Operation queue files in temp/. Each request is recorded and kept after completion."""

import itertools
import os
import time

from distributed_fs.json_store import read_json, write_json
from distributed_fs.locking import safe_name
from distributed_fs.paths import TEMP_DIR

_SEQUENCE = itertools.count(1)


class OperationQueue:
    def submit(self, client_id, operation, target_file, parameters=None):
        """Create a pending request file and return its path (None if it cannot be written)."""
        now = time.time()
        sequence = next(_SEQUENCE)
        request_id = f"{int(now * 1000)}-{safe_name(client_id)}-{sequence}"
        path = os.path.join(TEMP_DIR, f"queue_{request_id}_{safe_name(operation).lower()}.json")
        record = {
            "request_id": request_id,
            "client_id": str(client_id),
            "timestamp": now,
            "operation": operation,
            "target_file": target_file,
            "parameters": parameters or {},
            "status": "pending",
            "response": None,
        }
        try:
            write_json(path, record)
        except OSError:
            return None
        return path

    def complete(self, path, status_code, message, data=None):
        """Attach the response (status code, message, data) to a request file."""
        if not path:
            return
        record = read_json(path, None)
        if not isinstance(record, dict):
            return
        code = int(status_code)
        record["status"] = "completed" if code < 400 else "failed"
        record["response"] = {"status_code": code, "message": str(message), "data": data}
        record["finished_at"] = time.time()
        try:
            write_json(path, record)
        except OSError:
            pass
