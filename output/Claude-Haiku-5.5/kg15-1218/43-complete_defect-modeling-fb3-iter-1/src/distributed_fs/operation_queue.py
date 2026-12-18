"""Operation queue files kept in temp/. They remain after the operation completes."""

import os
import time
import uuid

from distributed_fs.paths import TEMP_DIR
from distributed_fs.util import now_str, read_json, safe_lock_name, write_json_atomic


class OperationQueue:
    def __init__(self):
        os.makedirs(TEMP_DIR, exist_ok=True)

    def enqueue(self, client_id, operation, target):
        request_id = uuid.uuid4().hex
        stamp = time.strftime("%Y%m%d%H%M%S")
        name = f"queue_{stamp}_{time.time_ns()}_{safe_lock_name(client_id)}_{request_id[:8]}.json"
        path = os.path.join(TEMP_DIR, name)
        write_json_atomic(path, {
            "request_id": request_id,
            "client_id": client_id,
            "request_timestamp": now_str(),
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "pending",
            "status_code": None,
            "message": "",
        })
        return path

    def complete(self, path, status_code, message):
        try:
            record = read_json(path, None)
            if not isinstance(record, dict):
                return
            record.update({
                "status": "completed" if status_code == 0 else "failed",
                "status_code": status_code,
                "message": message,
                "completed_time": now_str(),
            })
            write_json_atomic(path, record)
        except OSError:
            pass
