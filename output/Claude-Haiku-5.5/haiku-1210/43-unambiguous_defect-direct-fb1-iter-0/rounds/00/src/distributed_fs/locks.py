"""Cross-process file locking based on exclusively created lock files.

A lock is acquired by creating the lock file with O_CREAT | O_EXCL, which is
atomic on Windows, Linux and macOS. The lock file stores the owner PID and the
acquisition time. A lock older than ``stale_after`` seconds is considered
expired (operation timeout) and is released automatically.
"""
import json
import os
import time

from distributed_fs.errors import FSError


class FileLock:
    """Lock identified by a resource name (lock file path)."""

    def __init__(self, lock_path, stale_after=30.0, wait=0.0, busy_message=None):
        self.lock_path = lock_path
        self.stale_after = float(stale_after)
        self.wait = float(wait)
        self.busy_message = busy_message or "Resource is busy, please retry later."
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return True
        return age > self.stale_after

    def acquire(self):
        """Try to acquire the lock, waiting up to ``self.wait`` seconds."""
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.lock_path)
                        continue
                    except FileNotFoundError:
                        continue
                    except OSError:
                        pass
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            try:
                payload = json.dumps({"pid": os.getpid(), "time": time.time()})
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.lock_path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire():
            raise FSError(self.busy_message)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
