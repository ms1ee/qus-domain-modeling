"""Atomic JSON persistence with lock-protected read-modify-write updates."""

import json
import os
import threading

from distributed_fs.filelock import FileLock


def read_json_file(path):
    """Return the parsed JSON object stored at path, or None if unavailable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write_json_file(path, data):
    """Write JSON atomically: write a temporary file, then replace the target."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


class JsonStore:
    """A JSON document shared between processes, guarded by a file lock."""

    def __init__(self, path, default_factory, wait=30.0, stale_after=30.0):
        self.path = path
        self.lock_path = path + ".lock"
        self.default_factory = default_factory
        self.wait = wait
        self.stale_after = stale_after

    def read(self):
        data = read_json_file(self.path)
        if not isinstance(data, dict):
            return self.default_factory()
        return data

    def update(self, mutator):
        """Run mutator(data) under the lock and persist data if it returns normally."""
        lock = FileLock(self.lock_path, wait=self.wait, stale_after=self.stale_after,
                        busy_message="Storage is busy, please retry later.")
        with lock:
            data = self.read()
            result = mutator(data)
            write_json_file(self.path, data)
            return result
