"""Cross-process file locks built on fcntl (POSIX) or msvcrt (Windows).

A lock is held on a file inside temp/locks/. The lock file also carries
metadata (owner pid, acquisition time, timeout). If a lock is held longer
than its timeout, the lock file is treated as stale and released.
"""
import json
import os
import time

from distributed_fs.paths import LOCK_DIR

POLL_INTERVAL = 0.05


def _safe_name(resource):
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in resource)


def _try_lock_fd(fd):
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock_fd(fd):
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass


class FileLock:
    """Named inter-process lock with timeout-based stale release."""

    def __init__(self, resource, timeout=30):
        self.resource = resource
        self.timeout = float(timeout)
        self.path = os.path.join(LOCK_DIR, _safe_name(resource) + ".lock")
        self._fd = None

    def _open_locked(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        if not _try_lock_fd(fd):
            os.close(fd)
            return None
        # Make sure the locked file is still the one at self.path
        # (a stale lock file may have been removed by another process).
        try:
            fd_stat = os.fstat(fd)
            path_stat = os.stat(self.path)
            current = (fd_stat.st_ino == path_stat.st_ino
                       and fd_stat.st_dev == path_stat.st_dev)
        except OSError:
            current = False
        if not current:
            _unlock_fd(fd)
            os.close(fd)
            return None
        return fd

    def _write_metadata(self):
        info = json.dumps({
            "resource": self.resource,
            "pid": os.getpid(),
            "acquired_at": time.time(),
            "timeout": self.timeout,
        }).encode("utf-8")
        # Byte 0 is reserved for the Windows byte-range lock.
        os.lseek(self._fd, 1, os.SEEK_SET)
        os.write(self._fd, info)
        os.ftruncate(self._fd, 1 + len(info))

    def _is_expired(self):
        try:
            with open(self.path, "rb") as f:
                raw = f.read()
            info = json.loads(raw.decode("utf-8").strip() or "null")
        except (OSError, ValueError):
            return False
        if not isinstance(info, dict):
            return False
        acquired = float(info.get("acquired_at", time.time()))
        limit = float(info.get("timeout", self.timeout))
        return (time.time() - acquired) > limit

    def _remove_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        if self._fd is not None:
            return True
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            fd = self._open_locked()
            if fd is not None:
                self._fd = fd
                try:
                    self._write_metadata()
                except OSError:
                    pass
                return True
            if self._is_expired() and self._remove_stale():
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        """Release the lock and remove the lock file if it is still ours."""
        if self._fd is None:
            return
        try:
            fd_stat = os.fstat(self._fd)
            path_stat = os.stat(self.path)
            if (fd_stat.st_ino == path_stat.st_ino
                    and fd_stat.st_dev == path_stat.st_dev):
                os.remove(self.path)
        except OSError:
            pass
        _unlock_fd(self._fd)
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None
