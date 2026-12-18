"""File access control based on permission levels stored in config/permissions.json.

Rules:
  - The owner always has full access.
  - full:     non-owners may read, write and delete.
  - writable: non-owners may read and write, but not delete.
  - readonly: non-owners may only read.
  - private:  only the owner may access the file.
"""

from distributed_fs.config import (DEFAULT_PERMISSION, PERMISSION_LEVELS,
                                   PERMISSIONS_FILE, read_json, write_json)
from distributed_fs.filelock import ResourceLock
from distributed_fs.logger import log_permission_check

READ = "READ"
WRITE = "WRITE"
DELETE = "DELETE"


class PermissionManager:
    def load(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, file_id):
        level = self.load().get(file_id)
        return level if level in PERMISSION_LEVELS else DEFAULT_PERMISSION

    def _update(self, mutate):
        with ResourceLock("permissions", "permission-manager", timeout=30, wait=10):
            data = self.load()
            mutate(data)
            write_json(PERMISSIONS_FILE, data)

    def set_level(self, file_id, level):
        if level not in PERMISSION_LEVELS:
            raise ValueError("invalid permission level: %s" % level)
        self._update(lambda data: data.__setitem__(file_id, level))

    def remove(self, file_id):
        self._update(lambda data: data.pop(file_id, None))

    @staticmethod
    def is_allowed(user, owner, level, operation):
        if user == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in (READ, WRITE)
        if level == "readonly":
            return operation == READ
        return False

    def check(self, user, owner, file_id, operation, record=True):
        level = self.get_level(file_id)
        allowed = self.is_allowed(user, owner, level, operation)
        if record:
            log_permission_check(user, operation, file_id, level, allowed)
        return allowed
