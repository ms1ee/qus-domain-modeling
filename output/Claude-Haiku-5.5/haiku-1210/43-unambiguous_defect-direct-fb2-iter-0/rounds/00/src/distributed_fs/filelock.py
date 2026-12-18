"""Cross-platform inter-process lock built on exclusive lock-file creation.

A lock is held while its lock file exists. Creation uses O_CREAT | O_EXCL,
which is atomic on Linux, macOS and Windows. Lock files older than the
stale threshold (the operation timeout) are treated as abandoned and removed,
so a crashed or stuck process cannot hold a resource forever.
"""

import json
import os
import time

from distributed_fs.errors import FileBusyError


class FileLock:
    def __init__(self, path, wait=1.0, stale_after=30.0,
                 busy_message="Resource is busy, please retry later."):
        self.path = path
        self.wait = float(wait)
        self.stale_after = float(stale_after)
        self.busy_message = busy_message
        self._held = False

    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove()
                    continue
                if time.monotonic() >= deadline:
                    raise FileBusyError(self.busy_message)
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, fh)
            self._held = True
            return self

    def release(self):
        if self._held:
            self._remove()
            self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
