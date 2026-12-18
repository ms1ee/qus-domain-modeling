"""Operation queue files kept in temp/ (they remain after completion)."""

import datetime
import os
import uuid

from distributed_fs.config import TEMP_DIR, read_json, write_json


def enqueue(client_id, operation, target, user):
    """Create a queue entry for a request and return its file path."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    now = datetime.datetime.now()
    request_id = uuid.uuid4().hex[:12]
    stamp = now.strftime("%Y%m%d%H%M%S%f")
    path = os.path.join(TEMP_DIR, "queue_%s_%s_%s.json" % (stamp, client_id, request_id))
    entry = {
        "request_id": request_id,
        "client_id": client_id,
        "user": user,
        "operation_type": operation,
        "target_file": target,
        "request_timestamp": now.isoformat(timespec="milliseconds"),
        "status": "queued",
        "pid": os.getpid(),
    }
    write_json(path, entry)
    return path


def complete(path, status):
    """Update a queue entry with its final status."""
    entry = read_json(path, {})
    if not isinstance(entry, dict):
        entry = {}
    entry["status"] = status
    entry["completed_timestamp"] = datetime.datetime.now().isoformat(timespec="milliseconds")
    write_json(path, entry)
