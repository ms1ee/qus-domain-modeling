"""JSON persistence helpers with atomic writes and lock-protected updates."""

import json
import os
import time
import uuid

from distributed_fs.locks import FileLock


def read_json(path, default=None):
    """Read a JSON file, returning default if it is missing or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write data as JSON to path."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.02)


class JsonStore:
    """A JSON file shared between processes; updates are serialized by a lock."""

    def __init__(self, path, lock_name, default_factory, stale_after=30.0):
        self.path = path
        self.lock_name = lock_name
        self.default_factory = default_factory
        self.stale_after = float(stale_after)

    def read(self):
        data = read_json(self.path, None)
        if isinstance(data, dict):
            return data
        return self.default_factory()

    def update(self, mutator):
        """Run mutator(data) under the store lock and persist the result."""
        lock = FileLock(self.lock_name, stale_after=self.stale_after, wait=self.stale_after)
        with lock:
            data = self.read()
            result = mutator(data)
            write_json(self.path, data)
            return result
