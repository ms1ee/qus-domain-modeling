"""Access permission storage and verification."""
from distributed_fs.config import load_json, save_json
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


class PermissionManager:
    """Stores per-file permission levels and verifies operations.

    Rules: the owner may always perform any operation.
      full      -> others may read, write, delete
      writable  -> others may read, write (not delete)
      readonly  -> others may read only
      private   -> others have no access
    """

    def __init__(self, logger, timeout_seconds=30):
        self.logger = logger
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def is_allowed(level, is_owner, operation):
        if is_owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False

    def _load(self):
        data = load_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, identifier):
        return self._load().get(identifier, DEFAULT_LEVEL)

    def _update(self, mutate):
        lock = ResourceLock("permissions", "system", self.timeout_seconds)
        if not lock.acquire(wait_seconds=5.0):
            raise FSError("Permission store is busy, please retry later.")
        try:
            data = self._load()
            mutate(data)
            save_json(PERMISSIONS_FILE, data)
        finally:
            lock.release()

    def set_level(self, identifier, level):
        self._update(lambda data: data.__setitem__(identifier, level))

    def remove_level(self, identifier):
        self._update(lambda data: data.pop(identifier, None))

    def check(self, user_id, owner, identifier, operation, level=None):
        """Verify an operation and log the verification result."""
        if level is None:
            level = self.get_level(identifier)
        allowed = self.is_allowed(level, user_id == owner, operation)
        verification = "GRANTED" if allowed else "DENIED"
        self.logger.log(user_id, "PERMISSION_CHECK", identifier, level, verification, operation)
        return allowed
