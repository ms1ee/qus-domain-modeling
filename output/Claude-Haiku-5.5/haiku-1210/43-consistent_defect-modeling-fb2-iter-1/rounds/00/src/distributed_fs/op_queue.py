"""Per-file operation queue files stored in temp/queue_<file>.json."""

import os
import uuid

from distributed_fs import paths
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.logger import now_iso


def queue_file_path(key):
    return os.path.join(paths.TEMP_DIR, f"queue_{key}.json")


def _modify(key, owner, timeout, mutate):
    path = queue_file_path(key)
    lock = FileLock(path + ".lock", owner, True, timeout)
    lock.acquire(wait=5.0)
    try:
        data = read_json(path, {})
        entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            entries = []
        result = mutate(entries)
        write_json(path, {"file": key, "entries": entries})
        return result
    finally:
        lock.release()


def enqueue(key, client_id, operation, owner, timeout):
    entry = {
        "id": uuid.uuid4().hex,
        "client_id": client_id,
        "operation": operation,
        "user": owner,
        "request_time": now_iso(),
        "status": "pending",
    }

    def add(entries):
        entries.append(entry)
        return entry["id"]

    return _modify(key, owner, timeout, add)


def complete(key, entry_id, status, owner, timeout):
    def update(entries):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id") == entry_id:
                entry["status"] = status
                entry["finish_time"] = now_iso()
                break

    _modify(key, owner, timeout, update)
