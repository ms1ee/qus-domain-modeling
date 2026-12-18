"""Atomic JSON persistence helpers shared by all modules."""
import copy
import json
import os
import tempfile

from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def read_json(path, default=None):
    """Read a JSON file. Returns a copy of `default` when missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (temp file + os.replace)."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def update_json(path, lock_resource, default, updater, timeout=30):
    """Read-modify-write a JSON file under an inter-process lock.

    `updater(data)` may mutate `data` and return a value. It may raise
    an exception to abort the update without writing.
    """
    lock = FileLock(lock_resource, timeout=timeout)
    if not lock.acquire(wait=5.0):
        raise FSError("System is busy, please retry later.")
    try:
        data = read_json(path, default)
        if not isinstance(data, dict):
            data = copy.deepcopy(default)
        result = updater(data)
        write_json(path, data)
        return result
    finally:
        lock.release()
