"""File permission levels and access checks, stored in config/permissions.json.

Permission levels:
  full      - anyone may read, write and delete
  writable  - anyone may read and write, but not delete
  readonly  - anyone may read; only the owner may write or delete
  private   - only the owner may access the file
The owner always has every right.
"""
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.lockfile import SYSTEM_BUSY_MESSAGE, locked
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


class AccessControl:
    def __init__(self, operation_timeout):
        self.timeout = float(operation_timeout)

    @staticmethod
    def _load():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def level_of(self, file_id):
        return self._load().get(file_id)

    def set_level(self, file_id, level):
        with locked("permissions", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE):
            data = self._load()
            data[file_id] = level
            write_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with locked("permissions", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE):
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json(PERMISSIONS_FILE, data)

    @staticmethod
    def is_allowed(level, owner, username, action):
        """Return True if ``username`` may perform ``action`` (read/write/delete)."""
        if username == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return action in ("read", "write")
        if level == "readonly":
            return action == "read"
        return False
