"""Cross-platform lock files (fcntl on POSIX, msvcrt on Windows)."""

import json
import os
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    """A lock identified by a resource name (lock file path).

    Exclusive locks record the owner pid and acquisition time in the lock file so that
    locks held longer than ``stale_after`` seconds can be broken automatically.
    Shared locks allow several processes to read concurrently.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, path, shared=False, stale_after=None):
        self.path = path
        self.shared = shared
        self.stale_after = stale_after
        self._fd = None

    def held(self):
        return self._fd is not None

    def try_acquire(self):
        """Try to take the lock without waiting. Returns True on success."""
        if self._fd is not None:
            return True
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(self.path, flags, 0o644)
        try:
            self._lock_descriptor(fd)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        if not self.shared:
            self._write_owner(fd)
        return True

    def _lock_descriptor(self, fd):
        if fcntl is not None:
            mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        elif msvcrt is not None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:  # pragma: no cover
            raise OSError("no file locking support available")

    def _write_owner(self, fd):
        payload = json.dumps({"pid": os.getpid(), "time": time.time()}).encode("utf-8")
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
            if hasattr(os, "ftruncate"):
                os.ftruncate(fd, len(payload))
        except OSError:
            pass

    def _owner_time(self):
        try:
            with open(self.path, "rb") as f:
                return float(json.loads(f.read().decode("utf-8"))["time"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _break_stale(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self, timeout=0.0):
        """Acquire the lock, waiting up to ``timeout`` seconds. Returns True if acquired."""
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            if self.try_acquire():
                return True
            if self.stale_after is not None and not self.shared:
                written = self._owner_time()
                if written is not None and time.time() - written > self.stale_after:
                    self._break_stale()
                    if self.try_acquire():
                        return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)
