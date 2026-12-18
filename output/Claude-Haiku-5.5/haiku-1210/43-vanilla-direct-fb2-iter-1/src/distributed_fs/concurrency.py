"""File locking and operation queue management.

Locks are implemented with fcntl.flock on POSIX systems and msvcrt.locking on
Windows. A lock file whose holder has not finished within the operation timeout
is treated as stale and automatically removed.
"""
import json
import os
import time
import uuid

from distributed_fs.config import read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:  # Windows
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

_WIN_LOCK_OFFSET = 0x40000000
_MAX_QUEUE_ENTRIES = 200


def _safe(resource):
    return "".join(c if (c.isalnum() or c in "-_.") else "_" for c in resource)


def _try_lock(fd, exclusive):
    try:
        if fcntl is not None:
            mode = (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
            fcntl.flock(fd, mode)
        elif msvcrt is not None:
            # Windows locking is exclusive only; shared requests are treated as exclusive.
            os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def _unlock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        elif msvcrt is not None:
            os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


class ResourceLock:
    """Inter-process lock identified by a resource name."""

    def __init__(self, resource, exclusive=True, wait_seconds=1.0, stale_after=30.0):
        self.resource = resource
        self.exclusive = exclusive
        self.wait_seconds = float(wait_seconds)
        self.stale_after = float(stale_after)
        self.path = os.path.join(TEMP_DIR, f"lock_{_safe(resource)}.lock")
        self._fd = None

    def _is_current(self, fd):
        try:
            st = os.stat(self.path)
            fst = os.fstat(fd)
        except OSError:
            return False
        return st.st_ino == fst.st_ino and st.st_dev == fst.st_dev

    def _is_stale(self, fd):
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            raw = os.read(fd, 4096)
            info = json.loads(raw.decode("utf-8"))
            stamp = float(info["time"])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return time.time() - stamp > self.stale_after

    def _write_info(self, fd):
        payload = json.dumps({
            "resource": self.resource,
            "pid": os.getpid(),
            "time": time.time(),
        }).encode("utf-8")
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
        except OSError:
            pass

    def acquire(self):
        """Try to acquire the lock, waiting up to wait_seconds. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.wait_seconds
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd, self.exclusive):
                if self._is_current(fd):
                    self._fd = fd
                    if self.exclusive:
                        self._write_info(fd)
                    return True
                # The lock file was replaced while we were waiting; retry on the new file.
                _unlock(fd)
                os.close(fd)
                continue
            stale = self._is_stale(fd)
            os.close(fd)
            if stale:
                _remove_quietly(self.path)
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        _unlock(self._fd)
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None


class OperationQueue:
    """Per-file operation queue stored in temp/queue_<file_id>.json."""

    def __init__(self, file_id):
        self.file_id = file_id
        self.path = os.path.join(TEMP_DIR, f"queue_{_safe(file_id)}.json")
        self.lock_resource = f"queue_{file_id}"

    def _lock(self):
        lock = ResourceLock(self.lock_resource, exclusive=True, wait_seconds=2.0)
        if not lock.acquire():
            raise FSError("Operation queue is busy. Please retry later.")
        return lock

    def _load(self):
        data = read_json(self.path, [])
        return data if isinstance(data, list) else []

    def enqueue(self, client_id, username, operation):
        """Record a pending operation and return its entry id."""
        entry = {
            "id": uuid.uuid4().hex,
            "client_id": client_id,
            "user": username,
            "timestamp": time.time(),
            "operation": operation,
            "status": "pending",
        }
        lock = self._lock()
        try:
            entries = self._load()
            entries.append(entry)
            write_json_atomic(self.path, entries[-_MAX_QUEUE_ENTRIES:])
        finally:
            lock.release()
        return entry["id"]

    def complete(self, entry_id, status):
        """Mark a queued operation as finished. Failures here are non-fatal."""
        try:
            lock = self._lock()
        except FSError:
            return
        try:
            entries = self._load()
            for entry in entries:
                if entry.get("id") == entry_id:
                    entry["status"] = status
                    entry["finished"] = time.time()
                    break
            write_json_atomic(self.path, entries)
        finally:
            lock.release()
