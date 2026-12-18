"""Cross-platform exclusive file locks based on O_EXCL lock files.

A lock file older than the stale threshold (the operation timeout) is
considered abandoned and is released automatically.
"""

import os
import time


class LockBusyError(Exception):
    """Raised when a lock cannot be acquired."""


class FileLock:
    def __init__(self, path, timeout=60.0, stale_after=60.0, poll_interval=0.05):
        self.path = path
        self.timeout = max(0.0, float(timeout))
        self.stale_after = float(stale_after)
        self.poll_interval = poll_interval
        self._held = False

    def acquire(self):
        """Try to acquire the lock, waiting up to self.timeout seconds."""
        if self._held:
            return True
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                if self._remove_if_stale():
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(self.poll_interval)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(f"{os.getpid()} {time.time():.3f}\n")
            self._held = True
            return True

    def release(self):
        """Release the lock if held by this object."""
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def _remove_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age > self.stale_after:
            try:
                os.remove(self.path)
                return True
            except OSError:
                return False
        return False

    def __enter__(self):
        if not self.acquire():
            raise LockBusyError(self.path)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
