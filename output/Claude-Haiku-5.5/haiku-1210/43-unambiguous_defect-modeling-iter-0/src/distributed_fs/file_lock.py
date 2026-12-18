"""Cross-platform lock files used for inter-process synchronization.

A lock is acquired by atomically creating a lock file (O_CREAT | O_EXCL) in
temp/. This works identically on Windows, Linux and macOS. A lock whose file is
older than the operation timeout is considered abandoned and is released
automatically.
"""
import json
import os
import re
import time

from distributed_fs import paths

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    def __init__(self, resource_name, owner="", timeout=30.0):
        safe_name = _UNSAFE_CHARS.sub("_", resource_name)
        self.lock_path = os.path.join(paths.TEMP_DIR, f"{safe_name}.lock")
        self.owner = str(owner)
        self.timeout = float(timeout)
        self.held = False

    def acquire(self, wait_seconds=0.0):
        """Try to acquire the lock, waiting up to wait_seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            if self._create():
                self.held = True
                return True
            if self._is_stale():
                self._remove()
                continue
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self.held:
            self._remove()
            self.held = False

    def _create(self):
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"owner": self.owner, "pid": os.getpid(), "acquired_at": time.time()}, handle)
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except OSError:
            return False
        return age > self.timeout

    def _remove(self):
        try:
            os.remove(self.lock_path)
        except OSError:
            pass
