"""Permission levels, access rules and the permission store."""
from distributed_fs.concurrency import ResourceLock
from distributed_fs.config import (
    DEFAULT_PERMISSION,
    PERMISSION_LEVELS,
    read_json,
    write_json_atomic,
)
from distributed_fs.errors import FSError
from distributed_fs.paths import PERMISSIONS_FILE


def is_allowed(user, owner, level, operation):
    """Decide whether user may perform operation ('read', 'write', 'delete') on a file.

    The file owner always has full rights. For other users:
      full      -> read, write, delete
      writable  -> read, write
      readonly  -> read
      private   -> nothing
    """
    if user == owner:
        return True
    if level == "private":
        return False
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


class PermissionStore:
    """Stores file permission levels in config/permissions.json keyed by file id."""

    def _load(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        level = self._load().get(file_id, DEFAULT_PERMISSION)
        return level if level in PERMISSION_LEVELS else DEFAULT_PERMISSION

    def _update(self, mutate):
        lock = ResourceLock("permissions", exclusive=True, wait_seconds=3.0)
        if not lock.acquire():
            raise FSError("Permission store is busy. Please retry later.")
        try:
            data = self._load()
            mutate(data)
            write_json_atomic(PERMISSIONS_FILE, data)
        finally:
            lock.release()

    def set(self, file_id, level):
        self._update(lambda data: data.__setitem__(file_id, level))

    def remove(self, file_id):
        self._update(lambda data: data.pop(file_id, None))
