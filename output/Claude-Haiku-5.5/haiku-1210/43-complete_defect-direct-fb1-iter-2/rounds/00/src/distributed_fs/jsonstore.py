"""Atomic JSON/binary file helpers and a cross-platform file lock.

The file lock is based on exclusive creation (O_CREAT | O_EXCL) of a lock
file, which works identically on Windows, Linux and macOS using only the
standard library. Lock files older than the operation timeout are treated
as abandoned and are removed automatically.
"""

import json
import os
import time

from distributed_fs.errors import FSError


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def _replace(tmp_path, path):
    last_error = None
    for _ in range(20):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError as exc:  # Windows may briefly lock files
            last_error = exc
            time.sleep(0.02)
    raise last_error


def write_bytes(path, data):
    """Atomically write bytes to ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(
        directory,
        f".{os.path.basename(path)}.{os.getpid()}.{time.time_ns()}.tmp",
    )
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    _replace(tmp_path, path)


def read_json(path, default):
    """Read a JSON document, returning ``default`` on any failure."""
    try:
        text = read_bytes(path).decode("utf-8")
        if not text.strip():
            return default
        return json.loads(text)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Atomically write ``data`` as JSON to ``path``."""
    write_bytes(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8"))


class FileLock:
    """Exclusive lock implemented with an O_EXCL lock file.

    Use ``blocking=False`` to fail immediately when the lock is held.
    """

    def __init__(self, path, timeout=30.0, blocking=True, poll_interval=0.05):
        self.path = path
        self.timeout = float(timeout)
        self.blocking = blocking
        self.poll_interval = poll_interval
        self._held = False

    def _is_stale(self):
        try:
            modified = os.path.getmtime(self.path)
        except OSError:
            return False
        return time.time() - modified > self.timeout

    def _break_stale(self):
        try:
            os.remove(self.path)
            return True
        except OSError:
            return False

    def acquire(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        deadline = time.time() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale() and self._break_stale():
                    continue
                if not self.blocking or time.time() >= deadline:
                    return False
                time.sleep(self.poll_interval)
                continue
            try:
                os.write(fd, f"{os.getpid()} {time.time():.6f}\n".encode("ascii"))
            finally:
                os.close(fd)
            self._held = True
            return True

    def release(self):
        if self._held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self._held = False

    def __enter__(self):
        if not self.acquire():
            raise FSError("System busy: resource is locked, please retry later.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
