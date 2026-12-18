"""Permission levels, access checks and permission storage in config/."""
from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE
from distributed_fs.errors import FSError
from distributed_fs.locking import named_lock
from distributed_fs.oplog import log_operation
from distributed_fs.utils import atomic_write_json, read_json

DEFAULT_LEVEL = "private"


class PermissionManager:
    """Stores permission levels keyed by file identifier and enforces them.

    Levels:
      full      - everyone may read, write and delete
      writable  - everyone may read and write, but not delete
      readonly  - everyone may read only
      private   - only the owner may access
    The owner always has full access to their own file.
    """

    @staticmethod
    def _load():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def set_level(self, file_id, level):
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        with named_lock("permissions"):
            data = self._load()
            data[file_id] = level
            atomic_write_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with named_lock("permissions"):
            data = self._load()
            data.pop(file_id, None)
            atomic_write_json(PERMISSIONS_FILE, data)

    def get_level(self, file_id):
        return self._load().get(file_id, DEFAULT_LEVEL)

    @staticmethod
    def is_allowed(username, owner, level, operation):
        if username == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False

    def allowed(self, username, owner, file_id, operation):
        return self.is_allowed(username, owner, self.get_level(file_id), operation)

    def check(self, username, client_id, owner, file_id, operation):
        """Verify permission, log the verification, and raise if denied."""
        level = self.get_level(file_id)
        ok = self.is_allowed(username, owner, level, operation)
        log_operation(
            username, client_id, "PERMISSION_CHECK", file_id,
            "ALLOWED" if ok else "DENIED",
            f"operation={operation} level={level}",
        )
        if not ok:
            raise FSError("Permission denied.")
