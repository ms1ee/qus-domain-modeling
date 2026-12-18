"""Cross-platform lock files based on exclusive file creation.

A lock is a file created with O_CREAT | O_EXCL in temp/locks/. It records the
holder token and acquisition time. A lock older than the stale threshold
(operation timeout) is considered abandoned and is removed automatically.
"""
import json
import os
import time
import uuid

from distributed_fs.paths import LOCK_DIR

DEFAULT_STALE_SECONDS = 30
POLL_INTERVAL = 0.05


class FileLock:
    def __init__(self, name, stale_after=DEFAULT_STALE_SECONDS):
        safe = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in name)
        self.name = name
        self.path = os.path.join(LOCK_DIR, safe + ".lock")
        self.stale_after = float(stale_after)
        self.token = f"{os.getpid()}-{uuid.uuid4().hex}"
        self.held = False

    def _is_stale(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            acquired = float(data["acquired_time"])
        except (ValueError, KeyError, TypeError):
            try:
                acquired = os.path.getmtime(self.path)
            except OSError:
                return False
        except OSError:
            return False
        return (time.time() - acquired) > self.stale_after

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    self._remove_file()
                    continue
                return False
            except OSError:
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "holder": self.token,
                        "pid": os.getpid(),
                        "resource": self.name,
                        "acquired_time": time.time(),
                    },
                    f,
                )
            self.held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.monotonic() + float(wait)
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL_INTERVAL)

    def release(self):
        if not self.held:
            return
        self.held = False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("holder") == self.token:
            self._remove_file()


def release_locks_held_by(pid):
    """Remove lock files left behind by a given process id."""
    if not os.path.isdir(LOCK_DIR):
        return
    prefix = f"{pid}-"
    for fname in os.listdir(LOCK_DIR):
        if not fname.endswith(".lock"):
            continue
        path = os.path.join(LOCK_DIR, fname)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if str(data.get("holder", "")).startswith(prefix):
                os.remove(path)
        except (OSError, ValueError, AttributeError):
            continue
