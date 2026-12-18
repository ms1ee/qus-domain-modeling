"""Cross-platform inter-process file lock.

The lock is an exclusively created lock file, which works identically on
Windows, Linux and macOS. A lock whose file has not been touched for longer
than the timeout is considered abandoned and is released automatically.
"""
import json
import os
import time


class FileLock:
    def __init__(self, path, timeout=60.0):
        self.path = path
        self.timeout = float(timeout)
        self._held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.timeout

    def acquire(self, wait=0.0, poll=0.05):
        """Try to acquire the lock, waiting up to ``wait`` seconds."""
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        deadline = time.time() + wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    try:
                        os.remove(self.path)
                        continue
                    except OSError:
                        pass
            else:
                try:
                    payload = {"pid": os.getpid(), "time": time.time()}
                    os.write(fd, json.dumps(payload).encode("utf-8"))
                finally:
                    os.close(fd)
                self._held = True
                return True
            if time.time() >= deadline:
                return False
            time.sleep(poll)

    def release(self):
        """Release the lock if this object holds it."""
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False
