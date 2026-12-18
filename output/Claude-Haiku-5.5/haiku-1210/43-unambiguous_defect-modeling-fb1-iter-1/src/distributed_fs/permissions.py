"""Permission levels, access rules and the permission store (config/permissions.json)."""

from distributed_fs.errors import FSError
from distributed_fs.json_store import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import PERMISSION_LEVELS, PERMISSIONS_FILE

ACTIONS = ("read", "write", "delete")
DEFAULT_LEVEL = "private"


def normalize_level(level):
    """Return the lower-case permission level, or None if it is not a valid level."""
    if not isinstance(level, str):
        return None
    value = level.strip().lower()
    return value if value in PERMISSION_LEVELS else None


def is_allowed(level, owner, user, action):
    """Decide whether user may perform action on a file owned by owner.

    - The owner always has full access.
    - full:     every user may read, write and delete.
    - writable: every user may read and write; only the owner may delete.
    - readonly: every user may read; only the owner may write or delete.
    - private:  only the owner may access the file.
    """
    if action not in ACTIONS:
        raise ValueError(f"Unknown action: {action}")
    if user == owner:
        return True
    level = normalize_level(level) or DEFAULT_LEVEL
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False


class PermissionStore:
    """Maps file identifiers ({owner}_{name}) to permission levels."""

    def __init__(self, path=PERMISSIONS_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, identifier):
        return normalize_level(self._load().get(identifier)) or DEFAULT_LEVEL

    def _update(self, mutate):
        lock = FileLock("permissions", "permission-store", timeout_seconds=10, wait_seconds=10)
        if not lock.acquire():
            raise FSError("Permission store is busy. Please retry later.")
        try:
            data = self._load()
            mutate(data)
            write_json(self.path, data)
        finally:
            lock.release()

    def set(self, identifier, level):
        def mutate(data):
            data[identifier] = level

        self._update(mutate)

    def remove(self, identifier):
        def mutate(data):
            data.pop(identifier, None)

        self._update(mutate)
