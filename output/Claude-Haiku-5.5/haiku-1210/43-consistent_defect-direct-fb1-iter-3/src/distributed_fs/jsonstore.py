"""Atomic JSON persistence helpers used for shared state files."""

import json
import os
import time

from distributed_fs.locking import FileLock


def read_json(path, default_factory=dict):
    """Read a JSON file; return default_factory() if it is missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default_factory()


def write_json_atomic(path, data):
    """Write JSON to a temporary file and atomically move it into place."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for _ in range(10):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp_path, path)


def update_json(path, lock_path, mutator, default_factory=dict, timeout=10.0, stale_after=60.0):
    """Read-modify-write a JSON file under an exclusive inter-process lock.

    mutator(data) may modify data in place and returns a value, which is
    returned to the caller. If mutator raises, nothing is written.
    """
    with FileLock(lock_path, shared=False, timeout=timeout, stale_after=stale_after):
        data = read_json(path, default_factory)
        result = mutator(data)
        write_json_atomic(path, data)
        return result
