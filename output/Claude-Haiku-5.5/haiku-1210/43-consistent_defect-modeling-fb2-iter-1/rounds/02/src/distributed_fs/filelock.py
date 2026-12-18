"""Cross-platform file locking (fcntl on POSIX, msvcrt on Windows)."""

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

from distributed_fs.errors import FSError

BUSY_MESSAGE = "File is being written by another process. Please retry later."


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""


class FileLock:
    """Non-blocking (or briefly waiting) lock on a lock file.

    The lock file records the acquisition time. If a lock has been held for longer
    than the timeout, it is considered stale and is removed so the operation can
    proceed.
    """

    def __init__(self, path, owner, exclusive=True, timeout=60):
        self.path = path
        self.owner = str(owner)
        self.exclusive = bool(exclusive)
        self.timeout = float(timeout)
        self._fd = None

    def _try_lock(self, fd):
        if fcntl is not None:
            mode = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                return True
            except OSError:
                return False
        if msvcrt is not None:
            try:
                os.lseek(fd, 0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                return False
        return True

    def _read_stamp(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return float(data["acquired"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _write_stamp(self, fd):
        payload = json.dumps({
            "owner": self.owner,
            "exclusive": self.exclusive,
            "pid": os.getpid(),
            "acquired": time.time(),
        }).encode("utf-8")
        os.lseek(fd, 0)
        os.ftruncate(fd, 0)
        os.write(fd, payload)

    def acquire(self, wait=0.0):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + max(0.0, float(wait))
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                self._write_stamp(fd)
                return self
            os.close(fd)

            stamp = self._read_stamp()
            if stamp is not None and time.time() - stamp > self.timeout:
                try:
                    os.remove(self.path)
                except OSError as exc:
                    raise LockBusyError(BUSY_MESSAGE) from exc
                continue

            if time.time() >= deadline:
                raise LockBusyError(BUSY_MESSAGE)
            time.sleep(0.05)

    def release(self):
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)

    def __enter__(self):
        return self.acquire(wait=0.0)

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
