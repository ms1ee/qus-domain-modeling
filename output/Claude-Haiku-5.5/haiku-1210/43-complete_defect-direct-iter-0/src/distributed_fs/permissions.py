"""File access permissions stored in config/permissions.json."""

from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_permission_check
from distributed_fs.settings import PERMISSION_LEVELS, PERMISSIONS_FILE, read_json, write_json


def is_allowed(level, operation, is_owner):
    """Evaluate the access rules for one operation.

    full:     read, write and delete for everyone.
    writable: read and write for everyone; no deletion.
    readonly: read only for everyone.
    private:  everything, but only for the owner.
    """
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    if level == "private":
        return is_owner
    return False


class PermissionStore:
    def __init__(self, stale_after=30.0):
        self.stale_after = stale_after

    def _load(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        level = self._load().get(file_id)
        return level if level in PERMISSION_LEVELS else None

    def set(self, file_id, level):
        if level not in PERMISSION_LEVELS:
            raise ValueError(f"invalid permission level: {level}")
        with FileLock("permissions", exclusive=True, wait=5.0, stale_after=self.stale_after):
            data = self._load()
            data[file_id] = level
            write_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with FileLock("permissions", exclusive=True, wait=5.0, stale_after=self.stale_after):
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json(PERMISSIONS_FILE, data)

    def check(self, username, owner, file_id, operation):
        """Verify permission for an operation and log the verification result."""
        level = self.get(file_id)
        allowed = level is not None and is_allowed(level, operation, username == owner)
        log_permission_check(username, operation, file_id, level or "none", allowed)
        return allowed
