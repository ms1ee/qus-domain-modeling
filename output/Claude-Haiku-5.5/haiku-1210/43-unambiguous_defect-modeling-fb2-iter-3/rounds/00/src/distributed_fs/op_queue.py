"""Operation queue files kept in temp/.

Each mutating operation writes a queue file recording the client ID, the
request timestamp, the operation type and the target. The file is updated
with the result when the operation completes and remains in temp/.
"""
import os
import time

from distributed_fs.common import load_json, now_text, save_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, operation, target):
    """Create a queue file for a request and return its path."""
    stamp = time.strftime("%Y%m%d%H%M%S")
    file_name = f"queue_{stamp}_{time.time_ns()}_{client_id}_{operation}.json"
    path = os.path.join(TEMP_DIR, file_name)
    entry = {
        "queue_file": file_name,
        "client_id": client_id,
        "request_timestamp": now_text(),
        "operation": operation,
        "target": target,
        "status": "pending",
        "result": None,
    }
    save_json(path, entry)
    return path


def mark_done(path, status, result):
    """Record the completion status of a queue entry."""
    entry = load_json(path, {})
    if not isinstance(entry, dict) or not entry:
        return
    entry["status"] = status
    entry["result"] = result
    entry["completed_at"] = now_text()
    save_json(path, entry)


def pending_entries():
    """Return the queue entries still marked as pending."""
    result = []
    try:
        names = os.listdir(TEMP_DIR)
    except OSError:
        return result
    for name in sorted(names):
        if name.startswith("queue_") and name.endswith(".json"):
            entry = load_json(os.path.join(TEMP_DIR, name), {})
            if isinstance(entry, dict) and entry.get("status") == "pending":
                result.append(entry)
    return result
