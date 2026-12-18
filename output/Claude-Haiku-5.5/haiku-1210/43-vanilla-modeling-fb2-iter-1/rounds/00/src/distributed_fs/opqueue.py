"""Operation queue files (temp/queue_<file_id>.json).

Queue files record client id, request timestamp and operation type for each
mutating operation. Writes to the same file are serialized by the file lock,
which makes the queue entries execute in order. Entries are kept in the queue
file after the operation completes.
"""
import os
import re
import time
import uuid

from distributed_fs.config import OPERATION_TIMEOUT, TEMP_DIR, now_iso, read_json, write_json
from distributed_fs.filelock import FileLock

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


def queue_path(file_id):
    return os.path.join(TEMP_DIR, f"queue_{_SAFE_CHARS.sub('_', file_id)}.json")


def enqueue(file_id, client_id, operation_type):
    """Record a running operation; return its entry id."""
    entry_id = uuid.uuid4().hex
    now = time.time()
    with FileLock(f"queue_{file_id}"):
        path = queue_path(file_id)
        entries = read_json(path, [])
        for entry in entries:
            if entry.get("status") == "running" and \
                    now - entry.get("started_epoch", now) > OPERATION_TIMEOUT:
                entry["status"] = "timeout"
        entries.append({
            "id": entry_id,
            "client_id": client_id,
            "request_timestamp": now_iso(),
            "operation_type": operation_type,
            "status": "running",
            "started_epoch": now,
        })
        write_json(path, entries)
    return entry_id


def complete(file_id, entry_id, status="done"):
    with FileLock(f"queue_{file_id}"):
        path = queue_path(file_id)
        entries = read_json(path, [])
        for entry in entries:
            if entry.get("id") == entry_id:
                entry["status"] = status
                entry["finished_at"] = now_iso()
        write_json(path, entries)
