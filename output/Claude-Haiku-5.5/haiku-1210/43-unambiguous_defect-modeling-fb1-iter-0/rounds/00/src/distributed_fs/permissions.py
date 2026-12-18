"""Permission levels, access rules and the permission store."""
from distributed_fs.config import atomic_write_json, read_json
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.paths import PERMISSIONS_FILE

LEVEL_FULL = "full"
LEVEL_WRITABLE = "writable"
LEVEL_READONLY = "readonly"
LEVEL_PRIVATE = "private"
LEVELS = (LEVEL_FULL, LEVEL_WRITABLE, LEVEL_READONLY, LEVEL_PRIVATE)
DEFAULT_LEVEL = LEVEL_PRIVATE


def is_allowed(level, is_owner, operation):
    """Decide whether a user may perform operation (read, write, delete).

    The owner always has access. Other users are limited by the file level:
    full -> read/write/delete, writable -> read/write, readonly -> read,
    private -> nothing.
    """
    if is_owner:
        return True
    if level == LEVEL_FULL:
        return True
    if level == LEVEL_WRITABLE:
        return operation in ("read", "write")
    if level == LEVEL_READONLY:
        return operation == "read"
    return False


class PermissionStore:
    LOCK_NAME = "permissions"

    def __init__(self, lock_timeout=30):
        self.lock_timeout = lock_timeout

    def load(self):
        return read_json(PERMISSIONS_FILE, {})

    def get(self, file_id):
        return self.load().get(file_id, DEFAULT_LEVEL)

    def _update(self, mutate):
        lock = FileLock(self.LOCK_NAME, stale_after=self.lock_timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("System is busy, please retry later.")
        try:
            data = self.load()
            mutate(data)
            atomic_write_json(PERMISSIONS_FILE, data)
        finally:
            lock.release()

    def set(self, file_id, level):
        if level not in LEVELS:
            raise FSError("Invalid permission level.")
        self._update(lambda d: d.__setitem__(file_id, level))

    def remove(self, file_id):
        self._update(lambda d: d.pop(file_id, None))
