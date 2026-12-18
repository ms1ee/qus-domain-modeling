import contextlib
import copy
import json
import os
import time
import uuid

from distributed_fs.errors import FSError


def read_json(path, default=None):
    if default is None:
        default = {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def replace_file(src, dst):
    last_error = None
    for _ in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:  # Windows may briefly lock files
            last_error = exc
            time.sleep(0.05)
    raise last_error


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    replace_file(tmp_path, path)


class FileLock:
    """Cross-platform lock based on exclusive creation of a lock file.

    A lock older than `stale_after` seconds is considered abandoned and is
    automatically released.
    """

    def __init__(self, path, stale_after=60.0):
        self.path = path
        self.stale_after = float(stale_after)
        self.held = False

    def _is_stale(self):
        try:
            age = time.time() - os.path.getmtime(self.path)
        except OSError:
            return False
        return age > self.stale_after

    def try_acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        if os.path.exists(self.path) and self._is_stale():
            try:
                os.remove(self.path)
            except OSError:
                pass
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "acquired_at": time.time()}))
        self.held = True
        return True

    def release(self):
        if self.held:
            try:
                os.remove(self.path)
            except OSError:
                pass
            self.held = False


@contextlib.contextmanager
def locked(path, stale_after=60.0, wait_for=0.0, busy_message="Resource is busy, please retry later."):
    lock = FileLock(path, stale_after)
    deadline = time.time() + float(wait_for)
    while not lock.try_acquire():
        if time.time() >= deadline:
            raise FSError(busy_message)
        time.sleep(0.05)
    try:
        yield lock
    finally:
        lock.release()
