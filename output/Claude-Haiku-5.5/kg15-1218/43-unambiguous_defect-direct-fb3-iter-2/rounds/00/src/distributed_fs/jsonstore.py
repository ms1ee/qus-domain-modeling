"""JSON persistence helpers with atomic replacement and locked read-modify-write."""

import copy
import json
import os

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FileBusy
from distributed_fs.locking import FileLock


def read_json(path, default):
    """Read a JSON file; return a copy of ``default`` if missing or empty."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return copy.deepcopy(default)
    if not text.strip():
        return copy.deepcopy(default)
    try:
        return json.loads(text)
    except ValueError:
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (temporary file followed by os.replace)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def update_json(path, default, mutator):
    """Lock the JSON file, apply ``mutator(data)`` and store the result.

    The mutator may modify the dict in place; its return value is returned to the caller.
    """
    lock = FileLock(os.path.join(TEMP_DIR, os.path.basename(path) + ".lock"))
    if not lock.acquire(timeout=10.0):
        raise FileBusy("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        result = mutator(data)
        write_json(path, data)
        return result
    finally:
        lock.release()
