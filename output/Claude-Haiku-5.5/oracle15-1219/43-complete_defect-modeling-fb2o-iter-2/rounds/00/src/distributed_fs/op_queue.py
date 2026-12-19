"""Operation queue temporary files kept in temp/queue/ after completion."""

import os
import time
import uuid

from distributed_fs import settings


def enqueue(client_id, operation_type, target_file):
    """Record a request as a JSON file and return its path."""
    entry = {
        "client_id": client_id,
        "request_timestamp": time.time(),
        "request_time": settings.now_iso(),
        "operation_type": operation_type,
        "target_file": target_file or "",
        "pid": os.getpid(),
    }
    name = f"{time.time_ns()}_{client_id}_{operation_type}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(settings.QUEUE_DIR, name)
    settings.save_json(path, entry)
    return path
