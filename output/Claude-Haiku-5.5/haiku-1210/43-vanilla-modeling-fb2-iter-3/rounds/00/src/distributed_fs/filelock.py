"""Inter-process locks.

FileLock    : blocking-with-timeout exclusive lock using fcntl.flock (POSIX)
              or msvcrt.locking (Windows). Used for short critical sections
              on shared JSON state.
ResourceLock: per-resource write lock (O_EXCL lock file) with a timeout after
              which a stale lock is automatically released.
"""
import json
import os
import time

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None

from distributed_fs.utils import FSError, now_iso


class FileLock:
    def __init__(self, path, timeout=10.0, poll_interval=0.05):
        self.path = path
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._fd = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self._lock_fd(fd)
                self._fd = fd
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    os.close(fd)
                    raise FSError("Timed out waiting for file lock. Please retry later.")
                time.sleep(self.poll_interval)

    def __exit__(self, exc_type, exc, tb):
        if self._fd is not None:
            try:
                self._unlock_fd(self._fd)
            except OSError:
                pass
            os.close(self._fd)
            self._fd = None
        return False

    @staticmethod
    def _lock_fd(fd):
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    @staticmethod
    def _unlock_fd(fd):
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


class ResourceLock:
    """Exclusive write lock on a resource; expires after `timeout` seconds."""

    def __init__(self, path, owner, timeout=30.0):
        self.path = path
        self.owner = owner
        self.timeout = timeout
        self._held = False

    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                if _is_expired(self.path, self.timeout):
                    _remove_quietly(self.path)
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"owner": self.owner, "pid": os.getpid(),
                           "acquired_at": now_iso()}, fh)
            self._held = True
            return True
        return False

    def release(self):
        if self._held:
            _remove_quietly(self.path)
            self._held = False


def is_locked(path, timeout):
    """True if a resource lock file exists and has not expired."""
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False
    return age <= timeout


def _is_expired(path, timeout):
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return True  # vanished; retry acquisition
    return age > timeout


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass
