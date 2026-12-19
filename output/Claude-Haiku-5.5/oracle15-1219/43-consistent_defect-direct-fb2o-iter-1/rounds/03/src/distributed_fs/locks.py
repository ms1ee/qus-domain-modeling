"""Inter-process file locks built on fcntl (POSIX) or msvcrt (Windows)."""
import json
import os
import re
import time

from distributed_fs.errors import FSError, LOCK_BUSY_MESSAGE
from distributed_fs.paths import LOCKS_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

OPERATION_TIMEOUT = 60.0


def sanitize_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


class FileLock:
    """A lock identified by a resource name, stored as a file in temp/locks/.

    Exclusive locks are used for writes; shared locks for concurrent reads.
    An exclusive lock file whose holder has kept it longer than stale_after
    seconds is broken so that a stuck writer cannot block the system forever.
    Shared locks are never broken, because their lock files are not refreshed
    by readers and a live reader must keep its lock.
    """

    def __init__(self, resource, exclusive=True, timeout=0.0,
                 stale_after=OPERATION_TIMEOUT, owner=None):
        self.resource = resource
        self.exclusive = exclusive
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self.owner = dict(owner or {})
        self.path = os.path.join(LOCKS_DIR, sanitize_name(resource) + ".lock")
        self._fd = None

    def acquire(self):
        os.makedirs(LOCKS_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        broke_stale = False
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
            if self._try_lock(fd):
                self._fd = fd
                if self.exclusive:
                    self._write_metadata(fd)
                return self
            os.close(fd)
            if self.exclusive and not broke_stale and self._is_stale():
                broke_stale = True
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.monotonic() >= deadline:
                raise FSError(LOCK_BUSY_MESSAGE)
            time.sleep(0.05)

    def release(self):
        fd = self._fd
        if fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)
            self._fd = None

    def _try_lock(self, fd):
        try:
            if fcntl is not None:
                flags = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
                fcntl.flock(fd, flags | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _is_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except OSError:
            return False
        return time.time() - modified > self.stale_after

    def _write_metadata(self, fd):
        payload = dict(self.owner)
        payload.update({"pid": os.getpid(), "resource": self.resource, "time": time.time()})
        data = json.dumps(payload).encode("utf-8")
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                os.ftruncate(fd, 0)
            except (OSError, AttributeError):
                pass
            os.write(fd, data)
        except OSError:
            pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
