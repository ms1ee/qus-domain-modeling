"""Lock-file based inter-process locking with a 60-second staleness timeout.

A lock is acquired by atomically creating a lock file (O_CREAT | O_EXCL).
If a lock file is older than the operation timeout, it is considered left
behind by a timed-out operation and is automatically released.
"""

import json
import os
import time

from distributed_fs.errors import FSError

DEFAULT_TIMEOUT = 60.0
POLL_INTERVAL = 0.05
WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."


def _lock_age(lock_path):
    try:
        return time.time() - os.path.getmtime(lock_path)
    except OSError:
        return 0.0


def release(lock_path):
    """Remove a lock file if it exists."""
    try:
        os.remove(lock_path)
    except OSError:
        pass


def try_acquire(lock_path, owner, timeout=DEFAULT_TIMEOUT):
    """Try once to acquire the lock. Returns True on success."""
    os.makedirs(os.path.dirname(os.path.abspath(lock_path)), exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _lock_age(lock_path) <= timeout:
                return False
            # Stale lock: the holder exceeded the operation timeout.
            release(lock_path)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"owner": str(owner), "acquired_at": time.time()}, handle)
        return True
    return False


class FileLock:
    """Context manager for a lock file.

    ``wait`` is the number of seconds to keep retrying before giving up.
    On failure an ``FSError`` with ``busy_message`` is raised.
    """

    def __init__(self, lock_path, owner, wait=0.0, timeout=DEFAULT_TIMEOUT,
                 busy_message=WRITE_BUSY_MESSAGE):
        self.lock_path = lock_path
        self.owner = owner
        self.wait = wait
        self.timeout = timeout
        self.busy_message = busy_message
        self._held = False

    def __enter__(self):
        deadline = time.time() + self.wait
        while True:
            if try_acquire(self.lock_path, self.owner, self.timeout):
                self._held = True
                return self
            if time.time() >= deadline:
                raise FSError(self.busy_message)
            time.sleep(POLL_INTERVAL)

    def __exit__(self, exc_type, exc, tb):
        if self._held:
            release(self.lock_path)
            self._held = False
        return False
