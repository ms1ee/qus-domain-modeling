"""File access permission levels and checks.

Levels:
  full      - owner and all users may read, write and delete.
  writable  - owner and all users may read and write; only owner may delete.
  readonly  - all users may read; only owner may write or delete.
  private   - only the owner may read, write or delete.
The owner always has full access to their own files.
"""

from distributed_fs.errors import FSError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import PERMISSIONS_PATH

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def validate_level(level):
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: " + ", ".join(PERMISSION_LEVELS) + ".")
    return level


def is_allowed(username, owner, level, operation):
    """Return True if username may perform operation on a file with given owner/level."""
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in (OP_READ, OP_WRITE)
    if level == "readonly":
        return operation == OP_READ
    return False


class PermissionStore:
    """Permission table kept in config/permissions.json (file id -> level)."""

    def __init__(self, path=PERMISSIONS_PATH):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self._load().get(file_id, "private")

    def set(self, file_id, level):
        validate_level(level)
        data = self._load()
        data[file_id] = level
        write_json(self.path, data)

    def remove(self, file_id):
        data = self._load()
        if file_id in data:
            del data[file_id]
            write_json(self.path, data)

    def reset(self):
        write_json(self.path, {})
