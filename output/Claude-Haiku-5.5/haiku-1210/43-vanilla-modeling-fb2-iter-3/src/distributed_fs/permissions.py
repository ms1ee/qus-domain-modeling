"""Access permission levels and checks, stored in config/permissions.json."""
from distributed_fs.filelock import FileLock
from distributed_fs.utils import PERMISSION_LEVELS, read_json, write_json

# Operations allowed by each level for users other than the owner.
# "private" grants access to the owner only.
_RIGHTS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset({"read", "write", "delete"}),
}


def check_access(user, owner, level, operation):
    """Return True if `user` may perform `operation` ('read', 'write', 'delete')."""
    rights = _RIGHTS.get(level)
    if rights is None or operation not in rights:
        return False
    if level == "private":
        return user == owner
    return True


class PermissionStore:
    def __init__(self, path, lock_path):
        self._path = path
        self._lock_path = lock_path

    def _load(self):
        data = read_json(self._path, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, file_id):
        level = self._load().get(file_id)
        return level if level in PERMISSION_LEVELS else None

    def set_level(self, file_id, level):
        with FileLock(self._lock_path):
            data = self._load()
            data[file_id] = level
            write_json(self._path, data)

    def remove(self, file_id):
        with FileLock(self._lock_path):
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json(self._path, data)
