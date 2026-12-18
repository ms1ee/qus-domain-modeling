"""Operation queue files in temp/ (queue_<identifier>.json).

Each operation on a file is recorded with client ID, request timestamp and
operation type. Files are kept after completion as an audit trail.
"""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.jsonstore import json_transaction

MAX_ENTRIES = 100


def queue_file(ident):
    return os.path.join(paths.TEMP_DIR, f"queue_{ident}.json")


def _lock_file(ident):
    return os.path.join(paths.TEMP_DIR, f"queue_{ident}.lock")


def _default(ident):
    return {"file": ident, "entries": []}


def enqueue(ident, client_id, operation, timeout=30.0):
    """Record a new request and return its entry."""
    now = time.time()
    entry = {
        "id": uuid.uuid4().hex,
        "client_id": client_id,
        "operation": operation,
        "timestamp": now,
        "status": "pending",
        "ahead": 0,
    }
    with json_transaction(queue_file(ident), _default(ident), _lock_file(ident), timeout) as data:
        entries = data.setdefault("entries", [])
        for other in entries:
            # Requests pending past the operation timeout are considered abandoned.
            if other.get("status") == "pending" and now - other.get("timestamp", now) > timeout:
                other["status"] = "expired"
        entry["ahead"] = sum(1 for other in entries if other.get("status") == "pending")
        entries.append(entry)
        del entries[:-MAX_ENTRIES]
    return entry


def complete(ident, entry_id, status="done", timeout=30.0):
    with json_transaction(queue_file(ident), _default(ident), _lock_file(ident), timeout) as data:
        for other in data.get("entries", []):
            if other.get("id") == entry_id:
                other["status"] = status
                other["finished"] = time.time()
