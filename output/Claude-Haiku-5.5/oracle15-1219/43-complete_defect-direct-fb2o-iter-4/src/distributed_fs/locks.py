"""Cross-process exclusive lock based on O_CREAT | O_EXCL lock files.

Lock files live in temp/ and are named by a hash of the resource name.
A lock whose file is older than the operation timeout is considered
abandoned by a crashed or stalled process and is broken automatically.
"""
import hashlib
import os
import time

from distributed_fs.paths import TEMP_DIR


class FileLock:
    def __init__(self, resource, timeout=30.0):
        digest = hashlib.sha1(resource.encode("utf-8")).hexdigest()[:24]
        self.resource = resource
        self.path = os.path.join(TEMP_DIR, f"{digest}.lock")
        self.timeout = float(timeout)
        self._fd = None

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self, blocking_wait=0.0):
        """Try to acquire the lock, waiting up to blocking_wait seconds.

        Returns True when the lock is held by this object.
        """
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.time() + max(0.0, float(blocking_wait))
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {self.resource} {time.time()}".encode("utf-8"))
                self._fd = fd
                return True
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.path)
                        continue
                    except OSError:
                        pass
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def release(self):
        if self._fd is None:
            return
        try:
            os.close(self._fd)
        finally:
            self._fd = None
        try:
            os.remove(self.path)
        except OSError:
            pass
