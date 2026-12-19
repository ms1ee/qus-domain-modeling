"""Access control rules, permission verification logging and JSON registries."""
from distributed_fs.config import DEFAULT_PERMISSION, PERMISSION_LEVELS
from distributed_fs.filelock import locked
from distributed_fs.oplog import log_operation
from distributed_fs.utils import read_json, write_json

REGISTRY_WAIT_SECONDS = 5
REGISTRY_BUSY_MESSAGE = "Configuration is busy, please retry later."


def is_allowed(username, owner, level, action):
    """Rules:
    private  - owner only, for every action.
    readonly - anyone may read; nobody may write or delete.
    writable - anyone may read and write; nobody may delete.
    full     - anyone may read, write and delete.
    """
    if level not in PERMISSION_LEVELS:
        level = DEFAULT_PERMISSION
    if level == "private":
        return username == owner
    if action == "read":
        return True
    if action == "write":
        return level in ("full", "writable")
    if action == "delete":
        return level == "full"
    return False


def check_permission(username, owner, file_id, level, action):
    """Verify access and record the verification in the operation log."""
    allowed = is_allowed(username, owner, level, action)
    verdict = "GRANTED" if allowed else "DENIED"
    log_operation(username, "PERMISSION_CHECK", file_id,
                  f"{verdict} (action={action})", level)
    return allowed


class JsonRegistry:
    """A JSON dictionary stored in a configuration file, updated under a lock."""

    def __init__(self, path, lock_name, stale_after):
        self.path = path
        self.lock_name = lock_name
        self.stale_after = stale_after

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, key, default=None):
        return self._load().get(key, default)

    def items(self):
        return self._load()

    def set(self, key, value):
        with locked(self.lock_name, self.stale_after, REGISTRY_WAIT_SECONDS, REGISTRY_BUSY_MESSAGE):
            data = self._load()
            data[key] = value
            write_json(self.path, data)

    def remove(self, key):
        with locked(self.lock_name, self.stale_after, REGISTRY_WAIT_SECONDS, REGISTRY_BUSY_MESSAGE):
            data = self._load()
            data.pop(key, None)
            write_json(self.path, data)
