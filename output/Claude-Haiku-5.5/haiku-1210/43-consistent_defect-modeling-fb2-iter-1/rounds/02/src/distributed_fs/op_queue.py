"""Operation queue files stored in temp/queue_<filename> (JSON list, oldest first)."""

import os
import uuid

from distributed_fs import paths
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.logger import now_iso


def queue_file_path(file_name):
    return os.path.join(paths.TEMP_DIR, f"queue_{file_name}")


def _queue_lock_path(file_name):
    # Hidden lock file so that it does not match the queue_* pattern.
    return os.path.join(paths.TEMP_DIR, f".queue_{file_name}.lock")


def _modify(file_name, owner, timeout, mutate):
    path = queue_file_path(file_name)
    lock = FileLock(_queue_lock_path(file_name), owner, True, timeout)
    lock.acquire(wait=5.0)
    try:
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        result = mutate(entries)
        write_json(path, entries)
        return result
    finally:
        lock.release()


def enqueue(file_name, client_id, operation, owner, timeout):
    timestamp = now_iso()
    entry_id = uuid.uuid4().hex
    entry = {
        "entryId": entry_id,
        "clientId": client_id,
        "requestTimestamp": timestamp,
        "operationType": operation,
        "targetFile": file_name,
        "user": owner,
        "status": "pending",
        "client_id": client_id,
        "request_timestamp": timestamp,
        "operation_type": operation,
        "target_file": file_name,
    }

    def add(entries):
        entries.append(entry)
        return entry_id

    return _modify(file_name, owner, timeout, add)


def complete(file_name, entry_id, status, owner, timeout):
    def update(entries):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("entryId") == entry_id:
                entry["status"] = status
                entry["finishTime"] = now_iso()
                break

    _modify(file_name, owner, timeout, update)
