"""Cross-process file locks built on fcntl (POSIX) or msvcrt (Windows).

Exclusive locks record their owner and timestamp in the lock file. If an
exclusive lock has been held longer than the operation timeout, the lock file
is removed so that waiting processes can proceed.
"""

import contextlib
import os
import time

from distributed_fs import config

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class LockBusyError(Exception):
    """The lock could not be acquired before the timeout expired."""


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in name)


class FileLock:
    """A lock on temp/<name>.lock, shared (read) or exclusive (write)."""

    def __init__(self, name, exclusive=True, timeout=2.0, stale_after=60.0):
        self.name = name
        self.path = os.path.join(config.TEMP_DIR, _safe_name(name) + ".lock")
        self.exclusive = bool(exclusive)
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self._fd = None

    def _try_lock(self, fd):
        if fcntl is not None:
            mode = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                return True
            except OSError:
                return False
        # msvcrt only offers exclusive byte-range locks; shared requests use them too.
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(self, fd):
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

    def _is_stale(self):
        try:
            with open(self.path, "r") as handle:
                parts = handle.read().split()
            timestamp = float(parts[1])
        except (OSError, ValueError, IndexError):
            return False
        return (time.time() - timestamp) > self.stale_after

    def _write_owner(self, fd):
        data = ("%d %f" % (os.getpid(), time.time())).encode("ascii")
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, data)
        os.ftruncate(fd, len(data))

    def acquire(self):
        """Acquire the lock, waiting up to the configured timeout."""
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            if self._try_lock(fd):
                self._fd = fd
                if self.exclusive:
                    try:
                        self._write_owner(fd)
                    except OSError:
                        pass
                return
            os.close(fd)
            if self.exclusive and self._is_stale():
                # Operation exceeded the timeout: release the stale lock file.
                try:
                    os.remove(self.path)
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                raise LockBusyError("Lock '%s' is busy." % self.name)
            time.sleep(0.05)

    def release(self):
        """Release the lock if held."""
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            self._unlock(fd)
        except OSError:
            pass
        finally:
            os.close(fd)


@contextlib.contextmanager
def file_lock(name, exclusive=True, timeout=2.0, stale_after=60.0):
    """Context manager wrapping FileLock."""
    lock = FileLock(name, exclusive=exclusive, timeout=timeout, stale_after=stale_after)
    lock.acquire()
    try:
        yield lock
    finally:
        lock.release()
