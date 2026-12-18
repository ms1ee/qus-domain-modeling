"""Permission levels and access checks.

Levels:
  full     - shared access: read, write and delete by anyone
  writable - read and write by anyone, no deletion
  readonly - read only by anyone
  private  - only the owner

The owner always has complete access to their own files.
"""
import os

from distributed_fs.config import PERMISSIONS_FILE, TEMP_DIR, load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_permission_check

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
CREATE_PERMISSIONS = ("writable", "readonly", "private", "full")
DEFAULT_LEVEL = "private"

OPERATION_RULES = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}

PERMISSIONS_LOCK_FILE = os.path.join(TEMP_DIR, "permissions.lock")


class PermissionManager:
    def load(self):
        data = load_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, file_id):
        return self.load().get(file_id, DEFAULT_LEVEL)

    def _mutate(self, func):
        lock = FileLock(PERMISSIONS_LOCK_FILE, timeout=60.0)
        if not lock.acquire(wait=5.0):
            raise FSError("System busy, please retry later.")
        try:
            data = self.load()
            func(data)
            save_json(PERMISSIONS_FILE, data)
        finally:
            lock.release()

    def set_level(self, file_id, level):
        self._mutate(lambda data: data.__setitem__(file_id, level))

    def remove(self, file_id):
        self._mutate(lambda data: data.pop(file_id, None))

    def is_allowed(self, username, owner, file_id, operation):
        """Return whether the access is allowed, without logging."""
        if username == owner:
            return True
        level = self.get_level(file_id)
        return level in OPERATION_RULES.get(operation, ())

    def check(self, username, owner, file_id, operation):
        """Verify permission and record the verification in the operation log."""
        level = self.get_level(file_id)
        granted = self.is_allowed(username, owner, file_id, operation)
        log_permission_check(username, operation, file_id, level, granted)
        return granted
