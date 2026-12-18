"""Atomic JSON helpers, with lock-protected read-modify-write."""

import copy
import json
import os

from distributed_fs.filelock import FileLock


def read_json(path, default):
    """Read JSON from path; return a deep copy of default if missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def write_json(path, data):
    """Write JSON atomically (write temp file, then replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def update_json(path, default, mutator, lock_path, timeout=30.0):
    """Lock, load JSON, call mutator(data), save, and return mutator's result.

    If mutator raises, nothing is written and the exception propagates.
    """
    with FileLock(lock_path, shared=False, timeout=timeout, wait=True):
        data = read_json(path, default)
        result = mutator(data)
        write_json(path, data)
        return result
