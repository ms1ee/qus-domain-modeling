"""Atomic JSON persistence with locking for shared state."""
import copy
import json
import os

from distributed_fs.locking import FileLock


def read_json(path, default):
    if not os.path.exists(path):
        return copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def update_json(path, lock_name, default, mutate):
    """Read-modify-write a JSON document under a named lock.

    `mutate(data)` may modify data in place and return a value. If it raises,
    nothing is written.
    """
    with FileLock(lock_name):
        data = read_json(path, default)
        result = mutate(data)
        write_json(path, data)
    return result
