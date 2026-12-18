"""Cross-process file lock implemented with O_CREAT | O_EXCL lock files.

Lock files live in temp/<name>.lock. A lock whose file is older than the
operation timeout is considered abandoned and is removed automatically.
"""

import os
import time

from distributed_fs.config import TEMP_DIR


class FileLock:
    def __init__(self, name, stale_after=30.0):
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        self.name = name
        self.path = TEMP_DIR / f"{name}.lock"
        self.stale_after = float(stale_after)
        self._fd = None

    def _break_if_stale(self):
        try:
            age = time.time() - self.path.stat().st_mtime
        except FileNotFoundError:
            return True  # vanished meanwhile; retry
        if age > self.stale_after:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            return True
        return False

    def try_acquire(self):
        """Try once to acquire the lock without blocking."""
        for _ in range(3):
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not self._break_if_stale():
                    return False
                continue
            os.write(fd, f"{os.getpid()} {time.time():.3f}\n".encode("utf-8"))
            self._fd = fd
            return True
        return False

    def acquire(self, wait=0.0):
        """Acquire the lock, waiting up to `wait` seconds. Returns True on success."""
        deadline = time.monotonic() + max(0.0, float(wait))
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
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
            os.unlink(str(self.path))
        except FileNotFoundError:
            pass
