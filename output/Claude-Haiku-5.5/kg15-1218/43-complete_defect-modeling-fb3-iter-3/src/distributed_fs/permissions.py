"""Access permission storage and checks.

Permission levels:
  full      - owner: everything; others: read, write and delete
  writable  - owner: everything; others: read and write (no delete)
  readonly  - owner: everything; others: read only
  private   - owner only
"""

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"
_PERMISSION_BUSY = "Permission table is busy. Please retry later."


class PermissionManager:
    """Keeps the permission level of each file in config/permissions.json."""

    def get_level(self, file_id):
        table = read_json(PERMISSIONS_FILE, {})
        level = table.get(file_id, DEFAULT_LEVEL) if isinstance(table, dict) else DEFAULT_LEVEL
        return level if level in PERMISSION_LEVELS else DEFAULT_LEVEL

    def set_level(self, file_id, level):
        with ResourceLock("permissions", 30, 5.0, _PERMISSION_BUSY):
            table = read_json(PERMISSIONS_FILE, {})
            if not isinstance(table, dict):
                table = {}
            table[file_id] = level
            write_json(PERMISSIONS_FILE, table)

    def remove_level(self, file_id):
        with ResourceLock("permissions", 30, 5.0, _PERMISSION_BUSY):
            table = read_json(PERMISSIONS_FILE, {})
            if isinstance(table, dict) and file_id in table:
                del table[file_id]
                write_json(PERMISSIONS_FILE, table)

    @staticmethod
    def check(username, owner, level, operation):
        """Return True if username may perform operation (read/write/delete)."""
        if operation not in ("read", "write", "delete"):
            return False
        if username == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False
