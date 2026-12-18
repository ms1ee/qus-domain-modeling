"""Permission levels stored in config/permissions.json."""
from distributed_fs.config import PERMISSIONS_FILE, PERMISSION_LEVELS, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


class PermissionManager:
    """Stores per-file permission levels and evaluates access rules.

    Rules:
      full      - owner and others: read, write, delete
      writable  - owner and others: read, write (no delete for others)
      readonly  - everyone: read only (owner can delete their own file)
      private   - owner only: read, write, delete
    """

    def __init__(self, timeout=30.0):
        self.timeout = float(timeout)

    def get_level(self, identifier):
        data = read_json(PERMISSIONS_FILE, {})
        level = data.get(identifier, "private") if isinstance(data, dict) else "private"
        return level if level in PERMISSION_LEVELS else "private"

    def _update(self, fn):
        lock = FileLock("permissions", timeout=self.timeout, wait=5.0)
        if not lock.acquire():
            raise FSError("Permission store is busy. Please retry later.")
        try:
            data = read_json(PERMISSIONS_FILE, {})
            if not isinstance(data, dict):
                data = {}
            result = fn(data)
            write_json_atomic(PERMISSIONS_FILE, data)
            return result
        finally:
            lock.release()

    def set_level(self, identifier, level):
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")

        def put(data):
            data[identifier] = level

        self._update(put)

    def remove(self, identifier):
        def drop(data):
            data.pop(identifier, None)

        self._update(drop)

    @staticmethod
    def allowed(operation, is_owner, level):
        """Return True if the requested operation is permitted."""
        if level not in PERMISSION_LEVELS:
            return False
        if operation == "read":
            if is_owner:
                return True
            return level != "private"
        if operation == "write":
            if level == "readonly":
                return False
            if is_owner:
                return True
            return level in ("full", "writable")
        if operation == "delete":
            if is_owner:
                return True
            return level == "full"
        return False
