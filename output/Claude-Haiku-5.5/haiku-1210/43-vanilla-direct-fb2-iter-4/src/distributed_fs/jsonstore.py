"""Atomic JSON file helpers protected by file locks."""

import copy
import json
import os
import tempfile

from distributed_fs.errors import BusyError
from distributed_fs.filelock import FileLock


def read_json(path, default=None):
    """Read a JSON file, returning a copy of default if missing or invalid."""
    fallback = copy.deepcopy(default)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return fallback


def write_json_atomic(path, data):
    """Write JSON through a temporary file and an atomic rename."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def update_json(path, lock_file, default, mutator, timeout=5.0):
    """Read-modify-write a JSON file under an exclusive lock.

    mutator(data) may modify data in place and may return a value, which is
    returned to the caller.
    """
    lock = FileLock(lock_file, exclusive=True)
    if not lock.acquire(timeout=timeout):
        raise BusyError("Resource is busy. Please retry later.")
    try:
        data = read_json(path, default)
        result = mutator(data)
        write_json_atomic(path, data)
        return result
    finally:
        lock.release()
