"""Access permission management.

Levels:
  full      - read, write and delete by any user
  writable  - read and write by any user, deletion not allowed
  readonly  - read only by any user
  private   - only the owner may access the file
"""

from distributed_fs import paths
from distributed_fs.store import JsonStore

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALLOWED = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


class PermissionManager:
    def __init__(self, lock_timeout):
        self.store = JsonStore(paths.PERMISSIONS_FILE, dict, "permissions", lock_timeout)

    def get_level(self, identifier):
        value = self.store.read().get(identifier)
        return value if value in PERMISSION_LEVELS else None

    def set_level(self, identifier, level):
        if level not in PERMISSION_LEVELS:
            raise ValueError(f"Unknown permission level: {level}")

        def mutate(data):
            data[identifier] = level

        self.store.update(mutate)

    def remove(self, identifier):
        def mutate(data):
            data.pop(identifier, None)

        self.store.update(mutate)

    @staticmethod
    def is_allowed(username, owner, level, operation):
        """Return True if the user may perform operation ('read', 'write', 'delete')."""
        if level == "private":
            return username == owner
        return operation in _ALLOWED.get(level, frozenset())
