"""Operation queue records kept as JSON files in temp/ (queue_<file>.json)."""
import os
import time
import uuid

from .common import FSError, read_json, write_json
from .locks import run_locked
from .paths import TEMP_DIR

MAX_ENTRIES = 100


def queue_path(key):
    return os.path.join(TEMP_DIR, f"queue_{key}.json")


def _update(key, mutator):
    path = queue_path(key)
    lock_path = os.path.join(TEMP_DIR, f"queue_{key}.lock")

    def run():
        data = read_json(path, None)
        if not isinstance(data, dict) or not isinstance(data.get("operations"), list):
            data = {"file": key, "operations": []}
        result = mutator(data["operations"])
        data["operations"] = data["operations"][-MAX_ENTRIES:]
        write_json(path, data)
        return result

    try:
        return run_locked(lock_path, run, timeout=2.0)
    except (FSError, OSError):
        return None  # queue bookkeeping is best effort


def enqueue_operation(key, client_id, operation):
    entry = {
        "id": uuid.uuid4().hex,
        "client_id": client_id,
        "timestamp": round(time.time(), 6),
        "operation": operation,
        "status": "waiting",
    }
    _update(key, lambda ops: ops.append(entry))
    return entry


def complete_operation(key, entry, status):
    def mutate(ops):
        for item in ops:
            if isinstance(item, dict) and item.get("id") == entry["id"]:
                item["status"] = status
                return None
        return None

    _update(key, mutate)
