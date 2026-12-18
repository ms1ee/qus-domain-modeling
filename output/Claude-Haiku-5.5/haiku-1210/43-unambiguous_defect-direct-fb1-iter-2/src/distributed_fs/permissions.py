"""File access modes and permission verification."""
from distributed_fs.errors import FSError
from distributed_fs.fileio import read_json, write_json_atomic
from distributed_fs.locking import state_lock
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

LEVELS = ("full", "writable", "readonly", "private")


def is_allowed(username, owner, level, operation):
    """Decide whether ``username`` may perform ``operation`` ("read", "write", "delete").

    * The owner may do everything.
    * full: other users may read, write and delete.
    * writable: other users may read and write, but not delete.
    * readonly: other users may only read.
    * private: other users have no access.
    """
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


class PermissionManager:
    """Permission levels stored in config/permissions.json ({file_id: level})."""

    def __init__(self, timeout):
        self.timeout = float(timeout)

    def load(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, file_id):
        return self.load().get(file_id, "private")

    def set_level(self, file_id, level):
        with state_lock("permissions", "system", self.timeout):
            data = self.load()
            data[file_id] = level
            write_json_atomic(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with state_lock("permissions", "system", self.timeout):
            data = self.load()
            data.pop(file_id, None)
            write_json_atomic(PERMISSIONS_FILE, data)

    def check(self, username, file_id, owner, operation):
        """Verify permission, log the verification and raise on denial."""
        level = self.get_level(file_id)
        allowed = is_allowed(username, owner, level, operation)
        log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if allowed else "DENIED",
            f"operation={operation} level={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")
