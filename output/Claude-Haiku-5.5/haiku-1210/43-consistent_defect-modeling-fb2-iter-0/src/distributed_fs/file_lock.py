"""Cross-process file locks.

Locks are created with O_EXCL on a lock file, which is atomic on Windows,
Linux and macOS. A lock whose file is older than the operation timeout is
considered abandoned and is broken automatically.
"""
import json
import os
import time

from distributed_fs.paths import STATE_LOCK_FILE

STATE_LOCK_WAIT_SECONDS = 10.0


class FileLock:
    def __init__(self, lock_path, stale_after=60.0, owner=None):
        self.lock_path = lock_path
        self.stale_after = float(stale_after)
        self.owner = owner or str(os.getpid())
        self._held = False

    def try_acquire(self):
        """Try once to take the lock. Returns True on success."""
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._break_if_stale():
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"owner": self.owner, "pid": os.getpid(),
                           "acquired_at": time.time()}, handle)
            self._held = True
            return True
        return False

    def _break_if_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.lock_path)
        except FileNotFoundError:
            return True
        if age > self.stale_after:
            try:
                os.remove(self.lock_path)
            except FileNotFoundError:
                pass
            return True
        return False

    def acquire(self, wait_seconds=0.0):
        """Acquire the lock, polling until wait_seconds elapse."""
        deadline = time.monotonic() + wait_seconds
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)

    def release(self):
        if self._held:
            try:
                os.remove(self.lock_path)
            except FileNotFoundError:
                pass
            self._held = False


def state_lock(stale_after):
    """Lock protecting the shared session, index and permission state files."""
    return FileLock(STATE_LOCK_FILE, stale_after=stale_after, owner="state")
