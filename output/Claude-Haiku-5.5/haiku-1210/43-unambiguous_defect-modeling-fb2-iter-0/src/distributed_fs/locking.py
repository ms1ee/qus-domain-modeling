"""Lock files used for inter-process synchronisation.

A lock is a file created with O_CREAT | O_EXCL inside temp/, which works on
Windows, Linux and macOS alike. The file stores the owner token and the
acquisition time. Locks older than the operation timeout are considered
abandoned and are removed automatically.
"""
import json
import os
import re
import time
import uuid

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    POLL_INTERVAL = 0.05

    def __init__(self, name, lock_dir, timeout):
        os.makedirs(lock_dir, exist_ok=True)
        self.name = name
        self.path = os.path.join(lock_dir, _UNSAFE_CHARS.sub("_", name) + ".lock")
        self.timeout = float(timeout)
        self.token = "%d-%s" % (os.getpid(), uuid.uuid4().hex)
        self._held = False

    def _read_info(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = handle.read()
        except OSError:
            return None
        try:
            info = json.loads(raw)
        except ValueError:
            return {}
        return info if isinstance(info, dict) else {}

    def is_stale(self):
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            return False
        info = self._read_info() or {}
        acquired = info.get("acquired_at", mtime)
        if not isinstance(acquired, (int, float)):
            acquired = mtime
        return (time.time() - acquired) > self.timeout

    def is_held(self):
        return os.path.exists(self.path) and not self.is_stale()

    def _remove_file(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        deadline = time.time() + max(0.0, float(wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self.is_stale():
                    self._remove_file()
                    continue
                if time.time() >= deadline:
                    return False
                time.sleep(self.POLL_INTERVAL)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({
                    "token": self.token,
                    "pid": os.getpid(),
                    "resource": self.name,
                    "acquired_at": time.time(),
                }, handle)
            self._held = True
            return True

    def release(self):
        if not self._held:
            return
        self._held = False
        info = self._read_info()
        if info is None or info.get("token", self.token) == self.token:
            self._remove_file()

    def wait_free(self, timeout):
        """Block until nobody holds the lock (used by readers)."""
        deadline = time.time() + max(0.0, float(timeout))
        while self.is_held():
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)
        return True
