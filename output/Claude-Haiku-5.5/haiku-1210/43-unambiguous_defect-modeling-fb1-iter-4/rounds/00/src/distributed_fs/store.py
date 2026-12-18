"""Atomic JSON document storage protected by an inter-process lock."""

import json
import os
import threading

from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock

BUSY_MESSAGE = "System is busy, please retry later."


class JsonStore:
    def __init__(self, path, default_factory, lock_name, lock_timeout):
        self.path = path
        self._default_factory = default_factory
        self.lock_name = lock_name
        self.lock_timeout = lock_timeout

    def read(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return self._default_factory()
        if not isinstance(data, dict):
            return self._default_factory()
        return data

    def write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp_path = f"{self.path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(tmp_path, self.path)

    def update(self, mutator):
        """Run mutator(data) under the lock, then persist data. Returns mutator's result."""
        lock = FileLock(self.lock_name, self.lock_timeout, wait_seconds=5.0)
        if not lock.acquire():
            raise DFSError(BUSY_MESSAGE)
        try:
            data = self.read()
            result = mutator(data)
            self.write(data)
            return result
        finally:
            lock.release()
