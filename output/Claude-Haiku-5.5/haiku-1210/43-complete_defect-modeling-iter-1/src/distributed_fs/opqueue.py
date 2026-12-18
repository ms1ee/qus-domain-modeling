"""Operation queue records stored in temp/queue/.

Each operation writes a JSON record (client id, request timestamp, operation
type, target file, status). Records are kept after the operation completes.
"""

import datetime
import os
import time
import uuid

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import QUEUE_DIR


def _iso(timestamp):
    return datetime.datetime.fromtimestamp(timestamp).isoformat(timespec="milliseconds")


def _safe(text):
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(text))


def enqueue(client_id, operation_type, target_file):
    """Create a pending queue record and return its path."""
    now = time.time()
    name = f"{time.time_ns()}_{_safe(client_id)}_{uuid.uuid4().hex[:6]}.json"
    path = os.path.join(QUEUE_DIR, name)
    write_json(path, {
        "client_id": client_id,
        "request_timestamp": _iso(now),
        "operation_type": operation_type,
        "target_file": target_file,
        "status": "pending",
    })
    return path


def complete(path, status):
    """Mark a queue record as completed or failed."""
    entry = read_json(path, None)
    if not isinstance(entry, dict):
        entry = {}
    entry["status"] = status
    entry["completed_at"] = _iso(time.time())
    write_json(path, entry)
