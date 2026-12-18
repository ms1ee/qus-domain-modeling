"""Permission levels and access checks.

Levels:
  full      - read, write and delete for everyone
  writable  - read and write for everyone, no deletion
  readonly  - read only for everyone
  private   - only the owner may access the file

The owner of a file always has complete access.
"""
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.logger import log_event
from distributed_fs.paths import PERMISSIONS_FILE

LEVEL_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

DEFAULT_LEVEL = "private"

NON_OWNER_ACTIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def normalize_level(level):
    key = str(level).strip().lower()
    if key not in LEVEL_ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private.")
    return LEVEL_ALIASES[key]


class PermissionManager:
    def get_level(self, file_key):
        data = load_json(PERMISSIONS_FILE, {})
        if not isinstance(data, dict):
            return DEFAULT_LEVEL
        return data.get(file_key, DEFAULT_LEVEL)

    def set_level(self, file_key, level):
        """Caller must hold the metadata lock."""
        data = load_json(PERMISSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data[file_key] = level
        save_json(PERMISSIONS_FILE, data)

    def remove(self, file_key):
        """Caller must hold the metadata lock."""
        data = load_json(PERMISSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data.pop(file_key, None)
        save_json(PERMISSIONS_FILE, data)

    def allowed(self, username, owner, file_key, action):
        """Silent permission evaluation (no log entry)."""
        if username == owner:
            return True
        return action in NON_OWNER_ACTIONS.get(self.get_level(file_key), set())

    def check(self, username, owner, file_key, action):
        """Evaluate permission and record the verification in the operation log."""
        level = self.get_level(file_key)
        granted = username == owner or action in NON_OWNER_ACTIONS.get(level, set())
        log_event(
            username,
            "PERMISSION_CHECK",
            file_key,
            "GRANTED" if granted else "DENIED",
            f"operation={action} permission={level}",
        )
        return granted
