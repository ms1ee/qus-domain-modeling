"""Inter-process file locks with timeout-based release of stale locks."""

import json
import os
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


def _try_lock(fd):
    """Try to take an exclusive lock on fd without blocking."""
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            raise OSError("no file locking support available")
        return True
    except OSError:
        return False


def _unlock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


def _same_file(fd, path):
    """Check that the locked descriptor still refers to the file at path."""
    try:
        st_fd = os.fstat(fd)
        st_path = os.stat(path)
    except OSError:
        return False
    return (st_fd.st_ino, st_fd.st_dev) == (st_path.st_ino, st_path.st_dev)


class FileLock:
    """An exclusive, inter-process lock identified by a file path.

    The lock holder writes its PID and timestamp into the lock file. If the lock
    has been held longer than the timeout, the stale lock file is removed so that
    other processes can proceed.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, path, timeout=30.0):
        self.path = path
        self.timeout = float(timeout)
        self._fd = None

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd):
                if _same_file(fd, self.path):
                    self._fd = fd
                    self._write_owner_info(fd)
                    return True
                # The lock file was replaced while we waited; retry on the new one.
                _unlock(fd)
                os.close(fd)
                continue

            stale = self._is_stale()
            os.close(fd)
            if stale and self._remove_path():
                continue
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._fd is None:
            return
        _unlock(self._fd)
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def _write_owner_info(self, fd):
        payload = json.dumps({"pid": os.getpid(), "timestamp": time.time()}).encode("utf-8")
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
        except OSError:
            pass

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                stamp = float(json.load(handle)["timestamp"])
        except (OSError, ValueError, KeyError, TypeError):
            try:
                stamp = os.path.getmtime(self.path)
            except OSError:
                return False
        return time.time() - stamp > self.timeout

    def _remove_path(self):
        try:
            os.unlink(self.path)
            return True
        except OSError:
            return False


@contextmanager
def locked(path, timeout, wait=0.0, busy_message="System is busy. Please retry later."):
    """Context manager holding an exclusive lock on path.

    Raises FSError with busy_message if the lock cannot be acquired in time.
    """
    lock = FileLock(path, timeout)
    if not lock.acquire(wait):
        raise FSError(busy_message)
    try:
        yield lock
    finally:
        lock.release()
