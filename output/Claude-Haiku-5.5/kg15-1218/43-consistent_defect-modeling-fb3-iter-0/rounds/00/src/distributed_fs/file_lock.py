"""Cross-process file locks based on lock files in temp/.

On POSIX systems fcntl.flock is used (shared or exclusive). On Windows,
msvcrt.locking is used for exclusive locks. Exclusive holders record an
acquisition timestamp in a side file so that stale locks (older than the
operation timeout) can be broken.
"""
import os
import re
import time

from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.paths import TEMP_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


class FileLock:
    """A named lock stored under temp/."""

    def __init__(self, resource_name, timeout=60):
        safe = _UNSAFE.sub("_", resource_name)
        self.path = os.path.join(TEMP_DIR, safe + ".lock")
        self.info_path = self.path + ".info"
        self.timeout = timeout
        self._fd = None
        self._shared = False

    def acquire(self, shared=False, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            if self._try_acquire(shared):
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        """Release the lock if held."""
        if self._fd is None:
            return
        if not self._shared:
            try:
                os.remove(self.info_path)
            except OSError:
                pass
        try:
            if fcntl is not None:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(self._fd)
            self._fd = None

    def _open_lock_file(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        return os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)

    def _try_acquire(self, shared):
        fd = self._open_lock_file()
        if self._lock_fd(fd, shared):
            self._finish(fd, shared)
            return True
        os.close(fd)
        if self._is_stale():
            self._remove_stale()
            fd = self._open_lock_file()
            if self._lock_fd(fd, shared):
                self._finish(fd, shared)
                return True
            os.close(fd)
        return False

    def _lock_fd(self, fd, shared):
        try:
            if fcntl is not None:
                operation = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
                fcntl.flock(fd, operation)
            elif msvcrt is not None:
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _finish(self, fd, shared):
        self._fd = fd
        self._shared = shared
        if not shared:
            try:
                write_json_atomic(self.info_path, {"acquired_at": time.time(), "pid": os.getpid()})
            except OSError:
                pass

    def _is_stale(self):
        info = read_json(self.info_path, None)
        now = time.time()
        if isinstance(info, dict) and "acquired_at" in info:
            try:
                return now - float(info["acquired_at"]) > self.timeout
            except (TypeError, ValueError):
                return True
        try:
            return now - os.path.getmtime(self.path) > self.timeout
        except OSError:
            return False

    def _remove_stale(self):
        for path in (self.path, self.info_path):
            try:
                os.remove(path)
            except OSError:
                pass
