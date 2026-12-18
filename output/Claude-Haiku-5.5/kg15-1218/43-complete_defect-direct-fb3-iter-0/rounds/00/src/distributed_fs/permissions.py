"""Access-control rules and the permission store (config/permissions.json)."""

from distributed_fs import config, logger


class PermissionManager:
    """Permission levels:

    full      - owner: read/write/delete; others: read/write
    writable  - read and write for everyone; nobody may delete
    readonly  - read only for everyone
    private   - only the owner may access (read/write/delete)
    """

    @staticmethod
    def _load():
        data = config.read_json(config.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save(data):
        config.write_json(config.PERMISSIONS_FILE, data)

    def get_level(self, file_id):
        return self._load().get(file_id)

    def set_level(self, file_id, level):
        data = self._load()
        data[file_id] = level
        self._save(data)

    def remove(self, file_id):
        data = self._load()
        if file_id in data:
            del data[file_id]
            self._save(data)

    @staticmethod
    def is_allowed(user, owner, level, operation):
        is_owner = user == owner
        if level == "private":
            return is_owner
        if level == "readonly":
            return operation == "read"
        if level == "writable":
            return operation in ("read", "write")
        if level == "full":
            if is_owner:
                return operation in ("read", "write", "delete")
            return operation in ("read", "write")
        return False

    def check(self, user, owner, file_id, operation):
        """Verify permission, record the verification in the log, return bool."""
        level = self.get_level(file_id) or "private"
        allowed = self.is_allowed(user, owner, level, operation)
        logger.log_permission_check(user, operation, file_id, level, allowed)
        return allowed
