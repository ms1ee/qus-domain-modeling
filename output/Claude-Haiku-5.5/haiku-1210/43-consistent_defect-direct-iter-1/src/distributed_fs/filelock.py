"""Cross-platform inter-process file locks with stale-lock breaking."""
import os
import time

from distributed_fs.paths import TEMP_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


class FileLock:
    """A lock identified by a resource name, stored as temp/<name>.lock."""

    def __init__(self, name, shared=False, timeout=5.0, stale_after=60.0):
        safe_name = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in name)
        self.path = os.path.join(TEMP_DIR, safe_name + ".lock")
        self.shared = shared
        self.timeout = float(timeout)
        self.stale_after = float(stale_after)
        self._handle = None

    def _try_lock(self, handle):
        if fcntl is not None:
            mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
            fcntl.flock(handle.fileno(), mode | fcntl.LOCK_NB)
        elif msvcrt is not None:
            # msvcrt has no shared lock; shared requests are treated as exclusive.
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            raise OSError("No file locking support available")

    def _unlock(self, handle):
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def acquire(self):
        """Try to acquire the lock within the timeout. Returns True on success."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            handle = open(self.path, "a+")
            try:
                self._try_lock(handle)
            except OSError:
                handle.close()
                if self._is_stale():
                    # The holder exceeded the operation timeout: release the lock file.
                    try:
                        os.remove(self.path)
                    except OSError:
                        pass
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            self._handle = handle
            try:
                os.utime(self.path, None)
            except OSError:
                pass
            return True

    def release(self):
        """Release the lock if held."""
        handle = self._handle
        if handle is None:
            return
        self._handle = None
        self._unlock(handle)
        try:
            handle.close()
        except OSError:
            pass
