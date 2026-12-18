"""Cross-platform file-based locks and locked JSON updates."""

import json
import os
import time

from .config import read_json, write_json
from .errors import FSError


class FileLock:
    """Exclusive lock implemented with an O_EXCL lock file.

    A lock file older than the timeout is considered abandoned and is
    removed automatically.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, path, timeout):
        self.path = path
        self.timeout = float(timeout)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except FileNotFoundError:
            return False
        return age > self.timeout

    def try_acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.path)
                    except FileNotFoundError:
                        pass
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "acquired": time.time()}, handle)
            self._held = True
            return True
        return False

    def acquire(self, wait=0.0):
        deadline = time.monotonic() + wait
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        if self._held:
            self._held = False
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass


def locked_update(json_path, lock_path, mutator, default, timeout, busy_message):
    """Read a JSON file under a lock, apply mutator(data), and write it back."""
    lock = FileLock(lock_path, timeout)
    if not lock.acquire(wait=timeout):
        raise FSError(busy_message)
    try:
        data = read_json(json_path, default)
        result = mutator(data)
        write_json(json_path, data)
        return result
    finally:
        lock.release()
