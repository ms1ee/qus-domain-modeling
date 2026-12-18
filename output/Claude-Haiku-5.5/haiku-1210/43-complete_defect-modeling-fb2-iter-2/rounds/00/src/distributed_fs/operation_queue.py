"""Operation queue files kept in temp/ (one JSON file per operation)."""

import os
import time
import uuid

from distributed_fs.fsutil import write_json_atomic
from distributed_fs.settings import TEMP_DIR


def enqueue_operation(client_id, operation_type, target_file, status="COMPLETED"):
    """Record an operation in temp/. The file stays in temp/ after completion."""
    now = time.time()
    entry_id = uuid.uuid4().hex
    record = {
        "queue_entry_id": entry_id,
        "client_id": client_id,
        "request_timestamp": now,
        "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "operation_type": operation_type,
        "target_file": target_file,
        "status": status,
    }
    name = f"queue_{int(now * 1000)}_{client_id}_{entry_id[:8]}.json"
    path = os.path.join(TEMP_DIR, name)
    write_json_atomic(path, record)
    return path
