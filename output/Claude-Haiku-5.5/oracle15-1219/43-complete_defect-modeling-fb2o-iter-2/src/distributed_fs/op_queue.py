"""Operation queue temporary files kept in temp/ after the operation completes."""

import os
import time
import uuid

from distributed_fs import settings


def enqueue(client_id, operation_type, target_file):
    """Record a request as a JSON file directly in temp/ and return its path."""
    now = time.time()
    entry = {
        "client_id": client_id,
        "request_timestamp": now,
        "request_time": settings.now_iso(),
        "operation_type": operation_type,
        "target_file": target_file or "",
        "pid": os.getpid(),
    }
    name = f"queue_{time.time_ns()}_{client_id}_{operation_type}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(settings.TEMP_DIR, name)
    settings.save_json(path, entry)
    return path
