"""Inter-process communication helpers: JSON message files and operation queues in temp/."""

import json
import os
import secrets
import time

from distributed_fs import settings
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def exchange(kind, client_id, payload):
    """Write a JSON message file in temp/, read it back, remove it and return its payload."""
    os.makedirs(settings.TEMP_DIR, exist_ok=True)
    filename = "{}_client{}_{}_{}.json".format(kind, client_id, time.time_ns(), secrets.token_hex(4))
    path = os.path.join(settings.TEMP_DIR, filename)
    message = {"kind": kind, "client_id": client_id, "timestamp": time.time(), "payload": payload}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(message, handle)
    try:
        with open(path, encoding="utf-8") as handle:
            received = json.load(handle)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return received["payload"]


def cleanup_client(client_id):
    """Remove leftover request/response message files belonging to a client."""
    if not os.path.isdir(settings.TEMP_DIR):
        return
    prefixes = ("request_client{}_".format(client_id), "response_client{}_".format(client_id))
    for entry in os.listdir(settings.TEMP_DIR):
        if entry.startswith(prefixes):
            try:
                os.remove(os.path.join(settings.TEMP_DIR, entry))
            except OSError:
                pass


def queue_path(name):
    return os.path.join(settings.TEMP_DIR, "queue_{}.json".format(name))


def enqueue(name, client_id, operation, user, result):
    """Append an operation record to the queue file temp/queue_<name>.json.

    Queue files are kept after the operation completes. Recording is best-effort:
    if the queue lock stays busy, the record is skipped rather than failing the
    user's operation, so concurrent operations on the same file are never blocked
    by bookkeeping.
    """
    entry = {
        "client_id": client_id,
        "timestamp": time.time(),
        "operation": operation,
        "user": user,
        "result": result,
    }
    try:
        with FileLock("queue_{}".format(name), wait=10):
            path = queue_path(name)
            entries = settings.read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            settings.write_json_atomic(path, entries)
    except (FSError, OSError):
        pass
