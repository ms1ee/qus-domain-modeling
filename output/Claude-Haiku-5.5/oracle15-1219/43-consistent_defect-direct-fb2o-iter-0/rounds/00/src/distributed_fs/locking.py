"""Cross-process file locks built on fcntl (Unix) or msvcrt (Windows).

Lock files live in temp/. A lock whose file has not been touched for longer
than the operation timeout is considered stale and is broken automatically.
"""

import os
import re
import time

from distributed_fs.settings import OPERATION_TIMEOUT, TEMP_DIR

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - Unix
    msvcrt = None

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


class FileLock:
    """Lock identified by a resource name.

    shared=True allows several holders at once (used for reads).
    timeout is the number of seconds to keep retrying; 0 means try once.
    """

    def __init__(self, resource, shared=False, timeout=0.0, stale_after=OPERATION_TIMEOUT):
        self.resource = resource
        self.path = os.path.join(TEMP_DIR, _SAFE_CHARS.sub("_", resource) + ".lock")
        self.shared = shared
        self.timeout = float(timeout)
        self.stale_after = stale_after
        self._fd = None

    def acquire(self):
        os.makedirs(TEMP_DIR, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        stale_broken = False
        while True:
            if self._try_lock():
                return True
            if time.monotonic() >= deadline:
                if not stale_broken and self._is_stale():
                    stale_broken = True
                    self._break()
                    continue
                return False
            time.sleep(0.05)

    def _try_lock(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if fcntl is not None:
                mode = fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        try:
            os.utime(self.path, None)
        except OSError:
            pass
        return True

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def _break(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def release(self):
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)
