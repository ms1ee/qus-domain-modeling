"""File access permissions stored in config/permissions.json.

Keys are file identifiers ("{owner_id}_{file_name}"), values are one of
full, writable, readonly, private.
"""

from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE, load_json, save_json
from distributed_fs.locking import FileLock


class PermissionManager:
    def __init__(self, operation_timeout=30):
        self.operation_timeout = float(operation_timeout)

    def _lock(self):
        return FileLock("permissions", timeout=self.operation_timeout, wait=5.0,
                        busy_message="Permission store is busy. Please retry later.")

    @staticmethod
    def _read():
        data = load_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_mode(self, identifier):
        mode = self._read().get(identifier, "private")
        return mode if mode in PERMISSION_LEVELS else "private"

    def set_mode(self, identifier, mode):
        if mode not in PERMISSION_LEVELS:
            raise ValueError(f"Unknown permission: {mode}")
        with self._lock():
            data = self._read()
            data[identifier] = mode
            save_json(PERMISSIONS_FILE, data)

    def remove(self, identifier):
        with self._lock():
            data = self._read()
            if identifier in data:
                del data[identifier]
                save_json(PERMISSIONS_FILE, data)

    def reset(self):
        with self._lock():
            save_json(PERMISSIONS_FILE, {})

    @staticmethod
    def is_allowed(username, owner, mode, operation):
        """Return True if username may perform operation (read/write/delete).

        - The owner always has full control of the file.
        - full: read, write and delete by others.
        - writable: read and write by others, no deletion.
        - readonly: read by others only.
        - private: owner only.
        """
        if username == owner:
            return True
        if mode == "full":
            return operation in ("read", "write", "delete")
        if mode == "writable":
            return operation in ("read", "write")
        if mode == "readonly":
            return operation == "read"
        return False
