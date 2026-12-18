"""Inter-process locking helpers.

StateLock      - blocking exclusive lock (fcntl on POSIX, msvcrt on Windows)
                 protecting read-modify-write cycles on shared JSON state.
ResourceLock   - per-resource lock file with a timeout; stale locks are
                 released automatically once they exceed the timeout.
"""

import json
import os
import time

from distributed_fs.common import TEMP_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

STATE_LOCK_FILE = os.path.join(TEMP_DIR, "state.lock")


class StateLock:
    """Blocking, non-reentrant, cross-process exclusive lock."""

    def __init__(self, path=STATE_LOCK_FILE):
        self.path = path
        self._fh = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._fh = open(self.path, "a+b")
        try:
            if fcntl is not None:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
            elif msvcrt is not None:
                self._fh.seek(0)
                while True:
                    try:
                        msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        time.sleep(0.05)
        except BaseException:
            self._fh.close()
            self._fh = None
            raise
        return self

    def __exit__(self, exc_type, exc, tb):
        fh = self._fh
        self._fh = None
        try:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            fh.close()
        return False


class ResourceLock:
    """Non-blocking lock for a named resource (for example a file identifier).

    The lock is a file created with O_EXCL in temp/. A lock older than the
    timeout is considered abandoned and is removed automatically.
    """

    def __init__(self, resource, timeout):
        self.path = os.path.join(TEMP_DIR, f"{resource}.lock")
        self.timeout = float(timeout)
        self.held = False

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(3):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                return False
            try:
                payload = json.dumps({"pid": os.getpid(), "time": time.time()})
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self.held = True
            return True
        return False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        if self.held:
            self._remove()
            self.held = False
