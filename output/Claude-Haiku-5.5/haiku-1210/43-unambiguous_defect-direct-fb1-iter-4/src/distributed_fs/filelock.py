"""Cross-process lock files with stale-lock timeout.

A lock is a file created with O_CREAT | O_EXCL inside temp/, which is atomic on
Windows, Linux and macOS. Locks older than the operation timeout are considered
abandoned and are released automatically.
"""
import json
import os
import time

from distributed_fs import paths
from distributed_fs.errors import FSError


class FileLock:
    def __init__(self, name, stale_after=30):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        self.path = os.path.join(paths.TEMP_DIR, f"{name}.lock")
        self.stale_after = stale_after
        self._fd = None

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        self._release_if_stale()
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            os.write(fd, json.dumps({"pid": os.getpid(), "acquired": time.time()}).encode("utf-8"))
        except OSError:
            pass
        self._fd = fd
        return True

    def acquire(self, wait=0.0):
        """Acquire the lock, polling for up to `wait` seconds."""
        deadline = time.monotonic() + wait
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)

    def release(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            try:
                os.remove(self.path)
            except OSError:
                pass

    def _release_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return
        if age > self.stale_after:
            try:
                os.remove(self.path)
            except OSError:
                pass

    def __enter__(self):
        if not self.acquire(wait=5.0):
            raise FSError("System busy, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
