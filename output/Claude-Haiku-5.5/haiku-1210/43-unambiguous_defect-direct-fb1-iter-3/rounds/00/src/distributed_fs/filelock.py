"""Cross-platform file locking (fcntl on POSIX, msvcrt on Windows).

Each lock is a file in temp/. Locks held longer than the operation timeout
are considered abandoned and are broken automatically.
"""
import json
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import TEMP_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

DEFAULT_TIMEOUT = 30.0


def _try_lock(fd):
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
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


def _read_info(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


class FileLock:
    """Exclusive inter-process lock identified by a resource name."""

    def __init__(self, name, timeout=DEFAULT_TIMEOUT):
        self.name = name
        self.path = os.path.join(TEMP_DIR, f"{name}.lock")
        self.timeout = float(timeout)
        self._fd = None

    def try_acquire(self):
        """Try once to take the lock without waiting. Returns True on success."""
        if self._fd is not None:
            return True
        os.makedirs(TEMP_DIR, exist_ok=True)
        for _ in range(2):
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if _try_lock(fd):
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    os.ftruncate(fd, 0)
                    os.write(fd, json.dumps({"pid": os.getpid(), "time": time.time()}).encode("utf-8"))
                except OSError:
                    pass
                self._fd = fd
                return True

            info = _read_info(self.path)
            acquired = None
            if info and isinstance(info.get("time"), (int, float)):
                acquired = float(info["time"])
            if acquired is None:
                try:
                    acquired = os.path.getmtime(self.path)
                except OSError:
                    acquired = time.time()
            os.close(fd)

            if time.time() - acquired > self.timeout:
                # Holder exceeded the operation timeout: release the stale lock and retry.
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            return False
        return False

    def acquire(self, wait_timeout=5.0):
        deadline = time.time() + wait_timeout
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        _unlock(self._fd)
        try:
            os.close(self._fd)
        finally:
            self._fd = None

    def __enter__(self):
        if not self.acquire():
            raise FSError("System busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
