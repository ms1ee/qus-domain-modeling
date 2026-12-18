"""Cross-platform lock files and locked JSON transactions.

A lock is an exclusively created file in temp/locks/. A lock older than the
operation timeout is considered abandoned and is removed automatically.
"""

import copy
import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.settings import LOCKS_DIR, load_json, load_system_config, save_json


class FileLock:
    def __init__(self, name, timeout=None):
        if timeout is None:
            timeout = float(load_system_config()["operation_timeout"])
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        self.name = name
        self.timeout = float(timeout)
        self.path = os.path.join(LOCKS_DIR, safe + ".lock")
        self._held = False

    def _expired(self):
        """Remove the lock file if it is older than the timeout. Return True if caller may retry."""
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return True
        if age <= self.timeout:
            return False
        try:
            os.remove(self.path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return True

    def try_acquire(self):
        """Try to take the lock once without waiting."""
        os.makedirs(LOCKS_DIR, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._expired():
                    return False
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("%d %f" % (os.getpid(), time.time()))
            self._held = True
            return True
        return False

    def acquire_blocking(self, wait=None):
        """Wait up to `wait` seconds (default: the operation timeout) for the lock."""
        limit = self.timeout if wait is None else wait
        deadline = time.time() + limit
        while True:
            if self.try_acquire():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False


def transact_json(lock_name, path, default, mutate=None, busy_message="Resource is busy. Please retry later."):
    """Read-modify-write a JSON file under a lock.

    If mutate is None the loaded data is returned without saving.
    Otherwise mutate(data) is called, its result returned, and data saved.
    """
    lock = FileLock(lock_name)
    if not lock.acquire_blocking():
        raise FSError(busy_message)
    try:
        data = load_json(path, default)
        if not isinstance(data, dict):
            data = copy.deepcopy(default)
        if mutate is None:
            return data
        result = mutate(data)
        save_json(path, data)
        return result
    finally:
        lock.release()
