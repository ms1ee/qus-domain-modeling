"""Cross-process lock files based on exclusive file creation.

Creating a file with O_CREAT | O_EXCL is atomic on Windows, Linux and macOS,
so it is used as a portable lock primitive. Lock files older than their
stale threshold (the operation timeout) are considered abandoned and removed.
"""
import json
import os
import time

POLL_INTERVAL = 0.05


class FileLock:
    """A lock identified by a resource name (lock file path)."""

    def __init__(self, path, stale_after=30.0):
        self.path = path
        self.stale_after = float(stale_after)
        self._held = False

    def try_acquire(self):
        """Try once to take the lock. Returns True on success."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for attempt in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if attempt == 0 and self._is_stale():
                    self._remove_quietly()
                    continue
                return False
            try:
                payload = json.dumps({"pid": os.getpid(), "time": time.time()})
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            self._held = True
            return True
        return False

    def acquire(self, wait=5.0):
        """Take the lock, polling for up to ``wait`` seconds.

        Raises TimeoutError if the lock could not be obtained in time.
        """
        deadline = time.monotonic() + float(wait)
        while True:
            if self.try_acquire():
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"lock busy: {self.path}")
            time.sleep(POLL_INTERVAL)

    def release(self):
        if self._held:
            self._remove_quietly()
            self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
