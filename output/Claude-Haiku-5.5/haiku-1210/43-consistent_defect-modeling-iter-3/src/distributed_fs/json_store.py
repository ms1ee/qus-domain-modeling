"""Atomic JSON persistence guarded by lock files."""

import copy
import json
import os
import tempfile
import time

from distributed_fs.file_lock import FileLock


def read_json(path, default):
    """Read a JSON document, returning a copy of default when missing or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def _replace_with_retry(src, dst):
    for attempt in range(10):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.02)


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def write_json(path, data):
    """Write JSON atomically using a temporary file followed by a replace."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        _replace_with_retry(tmp_path, path)
    except BaseException:
        _remove_quietly(tmp_path)
        raise


class LockedJsonFile:
    """A JSON file whose read-modify-write cycles are serialized by a lock file."""

    def __init__(self, path, lock_path, stale_seconds=30.0, wait_seconds=5.0):
        self.path = path
        self.lock_path = lock_path
        self.stale_seconds = float(stale_seconds)
        self.wait_seconds = float(wait_seconds)

    def read(self, default):
        """Read the document without taking the lock (writes are atomic)."""
        return read_json(self.path, default)

    def update(self, mutator, default):
        """Apply mutator(data) under the lock, persist the result and return mutator's value."""
        lock = FileLock(self.lock_path, self.stale_seconds, self.wait_seconds)
        with lock:
            data = read_json(self.path, default)
            result = mutator(data)
            write_json(self.path, data)
            return result
