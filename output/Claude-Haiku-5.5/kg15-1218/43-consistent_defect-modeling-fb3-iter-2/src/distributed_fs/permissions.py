"""Access permission levels and the permission store in config/."""

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "read-only": "readonly",
    "private": "private",
}


def normalize_level(text):
    """Map user input to a permission level name."""
    key = (text or "").strip().lower()
    if key not in _ALIASES:
        raise FSError("Invalid permission level. Use writable, readonly, or private "
                      "(shared is also accepted).")
    return _ALIASES[key]


def is_allowed(user_id, owner_id, level, operation):
    """Decide whether ``user_id`` may perform ``operation`` on a file.

    operation is one of "read", "write", "delete".
    The owner always has full access.
    full     -> read, write, delete (shared access)
    writable -> read, write (no delete)
    readonly -> read only
    private  -> owner only
    """
    if user_id == owner_id:
        return True
    if level == "full":
        return operation in ("read", "write", "delete")
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


class PermissionStore(object):
    """Stores file permission levels in config/permissions.json."""

    def __init__(self, path=None):
        self.path = path or config.PERMISSIONS_FILE

    def _load(self):
        data = config.read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self._load().get(file_id, DEFAULT_LEVEL)

    def set(self, file_id, level):
        with FileLock("permissions", wait=5.0):
            data = self._load()
            data[file_id] = level
            config.write_json(self.path, data)

    def remove(self, file_id):
        with FileLock("permissions", wait=5.0):
            data = self._load()
            data.pop(file_id, None)
            config.write_json(self.path, data)
