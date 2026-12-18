"""Access permission levels stored in config/permissions.json."""
from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


class PermissionManager:
    """Permission rules:

    full      - read, write and delete for everyone.
    writable  - read and write for everyone; deletion is not allowed.
    readonly  - read only for everyone; write and delete are not allowed.
    private   - only the owner may read, write or delete.
    """

    def __init__(self, path, timeout):
        self.path = path
        self.timeout = timeout

    def _perms(self, data):
        perms = data.get("file_permissions") if isinstance(data, dict) else None
        return perms if isinstance(perms, dict) else {}

    def get_level(self, file_id):
        return self._perms(read_json(self.path, {})).get(file_id)

    def set_level(self, file_id, level):
        self._update(lambda perms: perms.__setitem__(file_id, level))

    def remove(self, file_id):
        self._update(lambda perms: perms.pop(file_id, None))

    def _update(self, fn):
        lock = FileLock("permissions", TEMP_DIR, self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError("Permission store is busy, please retry later.")
        try:
            data = read_json(self.path, {})
            if not isinstance(data, dict):
                data = {}
            perms = self._perms(data)
            fn(perms)
            data["file_permissions"] = perms
            write_json_atomic(self.path, data)
        finally:
            lock.release()

    @staticmethod
    def is_allowed(level, owner, user, operation):
        if level == "private":
            return user == owner
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False
