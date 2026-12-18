"""File permission storage and access rules.

Levels stored per file identifier ({owner}_{name}):
  full      - shared: read, write and delete for everyone
  writable  - read and write for everyone, no delete
  readonly  - read only for everyone
  private   - owner only
The owner always has full access to their own files.
"""

from distributed_fs import config

LEVEL_ALIASES = {
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
    "shared": "full",
    "full": "full",
}

DEFAULT_LEVEL = "private"


class PermissionManager:
    def _load(self):
        data = config.read_json(config.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save(self, data):
        config.write_json(config.PERMISSIONS_FILE, data)

    def get_level(self, file_id):
        return self._load().get(file_id, DEFAULT_LEVEL)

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
    def normalize(name):
        return LEVEL_ALIASES.get(str(name).lower())

    @staticmethod
    def is_allowed(user, owner, level, action):
        """action is one of 'read', 'write', 'delete'."""
        if user == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return action in ("read", "write")
        if level == "readonly":
            return action == "read"
        return False
