"""File helpers: atomic writes, JSON storage, and lock-protected JSON updates."""
import json
import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock

_REPLACE_ATTEMPTS = 20


def read_bytes(path):
    """Read a whole file as bytes. Raises OSError if it cannot be read."""
    with open(path, "rb") as handle:
        return handle.read()


def _replace(source, target):
    """os.replace with retries (Windows may briefly refuse replacement)."""
    last_error = None
    for _ in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(source, target)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    raise last_error


def atomic_write_bytes(path, data):
    """Write bytes to a temporary file and atomically move it into place."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        with open(temp_path, "wb") as handle:
            handle.write(data)
        _replace(temp_path, path)
    except OSError:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise


def read_json(path, default):
    """Load JSON from path; return default if missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, data):
    """Serialize data as JSON and write it atomically."""
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    atomic_write_bytes(path, text.encode("utf-8"))


def update_json(path, lock_name, default, mutate, wait=5.0):
    """Read-modify-write a JSON file under a named lock.

    mutate(data) may modify data in place and returns a value. If mutate
    raises, nothing is written. Returns the value returned by mutate.
    """
    lock = ResourceLock(lock_name)
    if not lock.acquire(wait=wait):
        raise FSError("System is busy. Please retry later.")
    try:
        data = read_json(path, default)
        result = mutate(data)
        write_json_atomic(path, data)
        return result
    finally:
        lock.release()
