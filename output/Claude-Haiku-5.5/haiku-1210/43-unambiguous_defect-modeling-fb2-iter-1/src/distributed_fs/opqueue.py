"""Operation queue files kept directly in temp/. Files remain after the operation completes."""

import os
import time

from distributed_fs import config
from distributed_fs.protocol import Request

PENDING = "PENDING"
DONE = "DONE"
FAILED = "FAILED"


def enqueue(request):
    """Record a request as a queue file in temp/ and return the queue file name."""
    file_name = f"queue_{time.time_ns()}_{request.client_id}_{request.request_id[:8]}.json"
    entry = {
        "queue_file": file_name,
        "client_id": request.client_id,
        "user_id": request.user_id,
        "request_timestamp": request.timestamp,
        "timestamp": request.timestamp,
        "operation_type": request.operation_type,
        "operation": request.operation_type,
        "target_file": request.target_file,
        "request_id": request.request_id,
        "status": PENDING,
    }
    config.write_json(os.path.join(config.TEMP_DIR, file_name), entry)
    return file_name


def finish(file_name, status, message=""):
    """Update the status of an existing queue file; the file itself is kept."""
    path = os.path.join(config.TEMP_DIR, file_name)
    entry = config.read_json(path, None)
    if not isinstance(entry, dict):
        return
    entry["status"] = status
    entry["message"] = message
    entry["finished_timestamp"] = time.time()
    config.write_json(path, entry)
