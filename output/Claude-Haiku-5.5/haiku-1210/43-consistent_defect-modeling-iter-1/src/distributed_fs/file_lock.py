"""Cross-platform non-blocking file locks with 60-second style stale-lock recovery."""
import os
import time

from distributed_fs.config import FSError

if os.name == "nt":
    import msvcrt
    fcntl = None
else:
    import fcntl
    msvcrt = None


class FileLock:
    """Exclusive lock backed by fcntl (POSIX) or msvcrt (Windows)."""

    def __init__(self, lock_path, timeout_seconds=60):
        self.lock_path = lock_path
        self.timeout_seconds = timeout_seconds
        self._fd = None

    def is_held(self):
        return self._fd is not None

    def _try_lock(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(self, fd):
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.timeout_seconds

    def _break_stale(self):
        try:
            os.remove(self.lock_path)
        except OSError:
            pass

    def _write_holder(self, holder):
        try:
            os.ftruncate(self._fd, 0)
            os.lseek(self._fd, 0, os.SEEK_SET)
            os.write(self._fd, f"{holder} {time.time():.3f}\n".encode("utf-8"))
        except OSError:
            pass

    def acquire(self, holder="unknown"):
        """Try to acquire the lock without blocking. Returns True on success."""
        for attempt in range(2):
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                self._write_holder(holder)
                return True
            os.close(fd)
            if attempt == 0 and self._is_stale():
                # The holder exceeded the operation timeout; release the resource.
                self._break_stale()
                continue
            break
        return False

    def release(self):
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        self._unlock(fd)
        try:
            os.close(fd)
        except OSError:
            pass


def acquire_with_wait(lock_path, holder, timeout_seconds=60, wait_seconds=10.0):
    """Repeatedly try to acquire a lock for a short period, then raise FSError."""
    lock = FileLock(lock_path, timeout_seconds)
    deadline = time.time() + wait_seconds
    while not lock.acquire(holder):
        if time.time() >= deadline:
            raise FSError("Resource is busy. Please retry later.")
        time.sleep(0.05)
    return lock
