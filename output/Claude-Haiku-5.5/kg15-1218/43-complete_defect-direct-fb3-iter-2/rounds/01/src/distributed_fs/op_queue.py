"""Operation queue files stored in temp/.

Every command received by the shell gets a queue file recording the client ID,
request timestamp, operation type and target. The file stays in temp/ after the
operation completes; its status field is updated to done or failed.
"""

import os
import time

from .config import TEMP_DIR, write_json


def enqueue(operation, target=None, user=None, args=None):
    """Create a queue file for an operation. Returns (path, record)."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    client_id = os.getpid()
    now = time.time()
    path = os.path.join(TEMP_DIR, f"queue_{client_id}_{time.time_ns()}.json")
    record = {
        "client_id": client_id,
        "request_timestamp": now,
        "timestamp": now,
        "user_id": user,
        "operation_type": operation,
        "operation": operation,
        "target_file": target,
        "target": target,
        "arguments": list(args or []),
        "status": "pending",
    }
    write_json(path, record)
    return path, record


def complete(path, record, status):
    """Update a queue file after the operation finished."""
    record["status"] = status
    record["completed_timestamp"] = time.time()
    write_json(path, record)
