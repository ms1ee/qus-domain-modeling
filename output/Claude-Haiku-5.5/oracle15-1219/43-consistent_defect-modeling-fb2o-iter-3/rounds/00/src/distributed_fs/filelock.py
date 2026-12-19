"""Cross-platform file locks used for inter-process synchronization."""

import contextlib
import json
import os
import time

from distributed_fs.config import TEMP_DIR
from distributed_fs.errors import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - Unix
    msvcrt = None


def safe_name(name):
    """Turn an arbitrary resource name into a safe file name fragment."""
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in name)


class FileLock:
    """A lock stored as a file in temp/. Exclusive locks record the holder
    and its acquisition time so that stale locks can be released after the
    operation timeout."""

    POLL_INTERVAL = 0.05

    def __init__(self, resource_name, timeout=30.0):
        self.resource_name = resource_name
        self.timeout = float(timeout)
        self.path = os.path.join(TEMP_DIR, safe_name(resource_name) + ".lock")
        self._fd = None
        self._exclusive = False

    def acquire(self, shared=False, wait=0.0):
        """Acquire the lock. Returns True on success, False if still busy
        after waiting ``wait`` seconds."""
        if self._fd is not None:
            return True
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        stale_checked = False
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd, exclusive=not shared):
                self._fd = fd
                self._exclusive = not shared
                if self._exclusive:
                    self._write_holder(fd)
                return True
            os.close(fd)
            if not stale_checked and self._is_stale():
                stale_checked = True
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if held."""
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        try:
            if fcntl is not None:
                if self._exclusive:
                    os.ftruncate(fd, 0)
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None and self._exclusive:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)

    @staticmethod
    def _try_lock(fd, exclusive):
        if fcntl is not None:
            mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                return True
            except OSError:
                return False
        if msvcrt is not None:
            if not exclusive:
                # Windows byte-range locks do not support shared mode here.
                return True
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                return False
        return True

    def _write_holder(self, fd):
        if fcntl is None:
            return
        record = json.dumps({
            "pid": os.getpid(),
            "resource": self.resource_name,
            "acquired_at": time.time(),
        }).encode("utf-8")
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, record)

    def _is_stale(self):
        """True when the recorded holder exceeded the operation timeout."""
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                content = handle.read()
            data = json.loads(content) if content.strip() else {}
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        acquired = data.get("acquired_at")
        return isinstance(acquired, (int, float)) and (time.time() - acquired) > self.timeout


@contextlib.contextmanager
def locked(resource_name, timeout=30.0, wait=0.0, shared=False):
    """Context manager holding an exclusive (or shared) lock on a resource."""
    lock = FileLock(resource_name, timeout)
    if not lock.acquire(shared=shared, wait=wait):
        raise FSError("Resource is busy, please retry later.")
    try:
        yield lock
    finally:
        lock.release()
