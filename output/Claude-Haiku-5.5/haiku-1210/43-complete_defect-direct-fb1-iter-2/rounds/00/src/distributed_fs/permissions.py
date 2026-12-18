"""Access permission storage and evaluation.

Permission levels (stored per file identifier in config/permissions.json):

  full      - owner: read/write/delete; others: read/write (no delete)
  writable  - owner and others: read/write; nobody may delete
  readonly  - owner and others: read only; nobody may write or delete
                (the owner may still read; others may read)
  private   - only the owner may read/write/delete

Rules implemented by ``is_allowed``:
  read   : owner always; others if level in (full, writable, readonly)
  write  : owner unless level == readonly; others if level in (full, writable)
  delete : owner only, and only if level in (full, private)
"""

import os

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError


class PermissionManager:
    def __init__(self, system_config):
        self.lock_timeout = float(system_config.get("operation_timeout", 30))
        self.lock_path = os.path.join(settings.TEMP_DIR, "permissions.lock")

    def _lock(self):
        return jsonstore.FileLock(self.lock_path, timeout=self.lock_timeout)

    def _load(self):
        data = jsonstore.read_json(settings.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, file_id):
        """Return the permission level of ``file_id`` or None if unknown."""
        return self._load().get(file_id)

    def set_level(self, file_id, level):
        if level not in settings.PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        try:
            with self._lock():
                data = self._load()
                data[file_id] = level
                jsonstore.write_json(settings.PERMISSIONS_FILE, data)
        except OSError as exc:
            raise FSError(f"Unable to store permission: {exc}")

    def remove(self, file_id):
        with self._lock():
            data = self._load()
            if file_id in data:
                data.pop(file_id, None)
                jsonstore.write_json(settings.PERMISSIONS_FILE, data)

    @staticmethod
    def is_allowed(username, owner, level, operation):
        """Evaluate whether ``username`` may perform ``operation``."""
        is_owner = username == owner
        if operation == "read":
            if is_owner:
                return True
            return level in ("full", "writable", "readonly")
        if operation == "write":
            if is_owner:
                return level != "readonly"
            return level in ("full", "writable")
        if operation == "delete":
            return is_owner and level in ("full", "private")
        return False
