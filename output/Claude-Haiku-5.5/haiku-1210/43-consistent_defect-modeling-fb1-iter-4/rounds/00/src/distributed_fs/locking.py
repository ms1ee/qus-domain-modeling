"""Cross-process file locks implemented with exclusive lock files in temp/.

Locks older than the operation timeout are considered stale and are released
automatically so that a crashed process cannot block resources forever.
"""
import json
import os
import time

from distributed_fs import paths

POLL_INTERVAL = 0.05


def _safe_name(name):
    return "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in name)


class FileLock:
    def __init__(self, resource, owner, timeout=60):
        self.resource = str(resource)
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.path = os.path.join(paths.TEMP_DIR, f"{_safe_name(self.resource)}.lock")
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        return age > self.timeout

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove_file()
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"owner": self.owner, "resource": self.resource,
                           "acquired": time.time()}, fh)
            self._held = True
            return True
        return False

    def acquire(self, wait_seconds=0.0):
        """Acquire the lock, waiting up to wait_seconds. Returns True on success."""
        deadline = time.time() + wait_seconds
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if self._held:
            self._remove_file()
            self._held = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
