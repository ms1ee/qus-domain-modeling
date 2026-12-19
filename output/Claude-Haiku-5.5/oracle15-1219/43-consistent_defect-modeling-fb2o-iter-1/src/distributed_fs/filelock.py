"""Cross-process file lock with stale-lock detection (fcntl on POSIX, msvcrt on Windows)."""

import json
import os
import time

from distributed_fs.config import OPERATION_TIMEOUT
from distributed_fs.jsonio import read_json

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    """Exclusive lock identified by a resource lock file in temp/.

    A lock whose holder recorded an acquisition time older than the timeout is
    considered stale and is broken automatically.
    """

    def __init__(self, path, timeout=OPERATION_TIMEOUT):
        self.path = path
        self.timeout = timeout
        self._handle = None

    def _try_lock(self, handle):
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(self, handle):
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            else:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        data = read_json(self.path, None)
        if not isinstance(data, dict):
            return False
        acquired = data.get("acquired_at")
        if not isinstance(acquired, (int, float)):
            return False
        return time.time() - acquired > self.timeout

    def _try_acquire_once(self):
        for _ in range(2):
            handle = open(self.path, "a+")
            if self._try_lock(handle):
                handle.seek(0)
                handle.truncate()
                handle.write(json.dumps({"acquired_at": time.time(), "pid": os.getpid()}))
                handle.flush()
                self._handle = handle
                return True
            handle.close()
            if not self._is_stale():
                return False
            try:
                os.remove(self.path)
            except OSError:
                pass
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        deadline = time.time() + wait
        while True:
            if self._try_acquire_once():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        """Release the lock if held. The lock file is kept in temp/."""
        if self._handle is None:
            return
        self._unlock(self._handle)
        try:
            self._handle.close()
        finally:
            self._handle = None
