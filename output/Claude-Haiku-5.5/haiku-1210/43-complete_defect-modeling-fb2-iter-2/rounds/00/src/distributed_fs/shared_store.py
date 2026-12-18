"""JSON state shared between processes, guarded by a lock file."""

from distributed_fs.errors import DFSError
from distributed_fs.fsutil import read_json, write_json_atomic


class SharedJsonStore:
    """A JSON dictionary file that several processes update under a lock."""

    def __init__(self, path, lock_name, locks, default_factory, wait=5.0):
        self.path = path
        self._lock_name = lock_name
        self._locks = locks
        self._default_factory = default_factory
        self._wait = wait

    def read(self):
        """Read without locking (writes are atomic, so the snapshot is consistent)."""
        data = read_json(self.path, self._default_factory())
        if not isinstance(data, dict):
            return self._default_factory()
        return data

    def update(self, mutate):
        """Apply ``mutate(data)`` under the lock and persist the result.

        If ``mutate`` raises, nothing is written and the exception propagates.
        """
        if not self._locks.acquire(self._lock_name, wait=self._wait):
            raise DFSError("System is busy, please retry later.")
        try:
            data = self.read()
            result = mutate(data)
            write_json_atomic(self.path, data)
            return result
        finally:
            self._locks.release(self._lock_name)
