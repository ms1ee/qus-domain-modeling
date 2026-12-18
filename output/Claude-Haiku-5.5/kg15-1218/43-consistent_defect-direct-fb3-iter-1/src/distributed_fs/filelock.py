"""Cross-process file lock built on exclusive lock-file creation.

A lock is a file created with O_CREAT | O_EXCL, which is atomic on Windows,
Linux and macOS. A lock whose file is older than the timeout is considered
abandoned and is removed automatically.
"""
import json
import os
import time


class FileLock:
    def __init__(self, path, timeout=60.0):
        self.path = path
        self.timeout = float(timeout)
        self._held = False

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.time() + max(0.0, float(wait))
        while True:
            try:
                directory = os.path.dirname(self.path)
                if directory:
                    os.makedirs(directory, exist_ok=True)
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._remove_quietly():
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)
                continue
            try:
                payload = json.dumps({"pid": os.getpid(), "acquired": time.time()}).encode("utf-8")
                os.write(fd, payload)
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False
