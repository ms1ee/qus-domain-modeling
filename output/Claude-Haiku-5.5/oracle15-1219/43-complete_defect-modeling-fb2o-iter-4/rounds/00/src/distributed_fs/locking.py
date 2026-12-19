"""Cross-process file locks implemented with exclusive lock files.

A lock is acquired by creating ``temp/locks/<resource>.lock`` with O_EXCL,
which is atomic on Windows, Linux and macOS. Locks older than the operation
timeout are considered abandoned and are released automatically.
"""
import json
import os
import re
import time
import uuid

from distributed_fs import paths


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, resource, owner, timeout=30):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", resource)
        self.resource = resource
        self.path = os.path.join(paths.LOCKS_DIR, safe_name + ".lock")
        self.owner = owner
        self.timeout = timeout
        self.token = uuid.uuid4().hex
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def _remove_quietly(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def try_acquire(self):
        """Try once to acquire the lock. Returns True on success."""
        os.makedirs(paths.LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._is_stale():
                    return False
                self._remove_quietly()  # operation timed out; release the stale lock
                continue
            record = {
                "resource": self.resource,
                "owner": self.owner,
                "acquired_at": time.time(),
                "timeout": self.timeout,
                "token": self.token,
            }
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(record, handle)
            self._held = True
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, polling for up to ``wait`` seconds."""
        deadline = time.time() + wait
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if this instance still owns it."""
        if not self._held:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                record = json.load(handle)
            if record.get("token") == self.token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._held = False
