"""Lock files stored in temp/ with timeout-based stale lock release."""
import json
import os
import time
import uuid

from distributed_fs.paths import DEFAULT_OPERATION_TIMEOUT, TEMP_DIR, safe_name


class ResourceLock:
    """Exclusive lock identified by a resource name.

    The lock is a file temp/<resource>.lock created with O_CREAT|O_EXCL.
    A lock older than the operation timeout is considered abandoned and is
    released automatically.
    """

    POLL_INTERVAL = 0.05

    def __init__(self, resource, timeout=DEFAULT_OPERATION_TIMEOUT):
        self.resource = resource
        self.timeout = timeout
        self.path = os.path.join(TEMP_DIR, safe_name(resource) + ".lock")
        self._token = None

    def _try_create(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        token = uuid.uuid4().hex
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({
                "token": token,
                "pid": os.getpid(),
                "resource": self.resource,
                "acquired_at": time.time(),
            }, handle)
        self._token = token
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self, wait=0.0):
        """Try to acquire the lock, waiting up to `wait` seconds.

        Returns True if acquired, False otherwise.
        """
        deadline = time.time() + wait
        while True:
            if self._try_create():
                return True
            if self._is_stale():
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                return False
            time.sleep(self.POLL_INTERVAL)

    def release(self):
        """Release the lock if this object still owns it."""
        if self._token is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if data.get("token") == self._token:
                os.remove(self.path)
        except (OSError, ValueError):
            pass
        self._token = None
