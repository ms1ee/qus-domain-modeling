"""JSON persistence helpers with atomic writes and locked read-modify-write."""

import copy
import hashlib
import json
import os
import threading
import time

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock


def sha256_hex(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def read_json(path, default):
    """Read a JSON file; return a copy of default if missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return copy.deepcopy(default)
    except json.JSONDecodeError:
        return copy.deepcopy(default)


def _replace_with_retry(source, target):
    last_error = None
    for _ in range(20):
        try:
            os.replace(source, target)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error


def write_bytes_atomic(path, data):
    """Write bytes to path via a temporary file and rename."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    _replace_with_retry(tmp_path, path)


def write_json(path, data):
    """Write data as pretty JSON atomically."""
    payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
    write_bytes_atomic(path, payload.encode("utf-8"))


def update_json(resource, path, default, mutate, wait=5.0):
    """Lock the resource, read JSON, call mutate(data), and write back.

    mutate may raise FSError to abort without writing. Its return value is
    returned to the caller.
    """
    lock = FileLock(resource)
    if not lock.acquire(wait=wait):
        raise FSError("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        result = mutate(data)
        write_json(path, data)
        return result
    finally:
        lock.release()
