"""Access permission rules and the permission configuration store."""

from distributed_fs.common import PERMISSIONS_FILE, read_json, write_json_atomic
from distributed_fs.filelock import FileLock

# Actions allowed for each access level. "owner" is used for the file owner.
ACTION_RIGHTS = {
    "owner": {"read", "write", "delete"},
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def is_allowed(level, action):
    return action in ACTION_RIGHTS.get(level, set())


class PermissionStore:
    """Stores file_id -> permission level in config/permissions.json."""

    @staticmethod
    def _load():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        with FileLock("permissions"):
            return self._load().get(file_id)

    def set(self, file_id, level):
        with FileLock("permissions"):
            data = self._load()
            data[file_id] = level
            write_json_atomic(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with FileLock("permissions"):
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json_atomic(PERMISSIONS_FILE, data)
