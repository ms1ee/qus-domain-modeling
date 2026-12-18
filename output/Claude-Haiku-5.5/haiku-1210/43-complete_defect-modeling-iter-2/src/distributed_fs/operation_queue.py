"""Operation queue files in temp/. They are kept after the operation completes."""
import itertools
import os
import re
import time

from distributed_fs import settings
from distributed_fs.settings import now_iso

_SEQUENCE = itertools.count(1)


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(text))


class OperationQueue:
    def __init__(self, temp_dir=None):
        self.temp_dir = temp_dir or settings.TEMP_DIR

    def enqueue(self, client_id, operation_type, user_id, target_file, parameters=None):
        os.makedirs(self.temp_dir, exist_ok=True)
        stamp = int(time.time() * 1000000)
        filename = (
            f"queue_{stamp}_{os.getpid()}_{_safe(client_id)}_"
            f"{_safe(operation_type.lower())}_{next(_SEQUENCE)}.json"
        )
        path = os.path.join(self.temp_dir, filename)
        record = {
            "client_id": client_id,
            "request_timestamp": now_iso(),
            "operation_type": operation_type,
            "user_id": user_id,
            "target_file": target_file,
            "parameters": parameters or {},
            "status": "pending",
            "response": None,
        }
        settings.write_json_atomic(path, record)
        return path

    def complete(self, path, status_code, message, data=None):
        record = settings.read_json(path, {})
        if not isinstance(record, dict):
            record = {}
        record["status"] = "completed" if status_code == 200 else "failed"
        record["completed_time"] = now_iso()
        record["response"] = {
            "status_code": status_code,
            "message": message,
            "data": data,
        }
        settings.write_json_atomic(path, record)
