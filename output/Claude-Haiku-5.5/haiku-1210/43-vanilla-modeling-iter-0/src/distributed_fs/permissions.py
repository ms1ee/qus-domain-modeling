"""Permission levels, access checks and the access rule store.

Levels:
  full      - read, write and delete
  writable  - read and write, no delete
  readonly  - read only
  private   - only the file owner (with full rights)
Access rules are stored in config/access_rules.json keyed by file identifier.
"""

from distributed_fs import config
from distributed_fs.config import read_json, write_json
from distributed_fs.filelock import locked
from distributed_fs.logger import log_operation

ACTION_READ = "read"
ACTION_WRITE = "write"
ACTION_DELETE = "delete"

DEFAULT_LEVEL = "private"

LEVEL_ACTIONS = {
    "full": frozenset({ACTION_READ, ACTION_WRITE, ACTION_DELETE}),
    "writable": frozenset({ACTION_READ, ACTION_WRITE}),
    "readonly": frozenset({ACTION_READ}),
    "private": frozenset(),
}


class AccessController:
    """Stores permission levels and verifies access for each operation."""

    def __init__(self, path=config.ACCESS_FILE):
        self.path = path

    def get_level(self, file_id):
        """Return the permission level of a file, or None if no rule exists."""
        return read_json(self.path, {}).get(file_id)

    def set_level(self, file_id, level):
        """Store the permission level of a file."""
        with locked("access_rules", timeout=config.OPERATION_TIMEOUT, wait=5,
                    busy_message="System is busy, please retry later."):
            rules = read_json(self.path, {})
            rules[file_id] = level
            write_json(self.path, rules)

    def remove(self, file_id):
        """Delete the permission rule of a file."""
        with locked("access_rules", timeout=config.OPERATION_TIMEOUT, wait=5,
                    busy_message="System is busy, please retry later."):
            rules = read_json(self.path, {})
            rules.pop(file_id, None)
            write_json(self.path, rules)

    def is_allowed(self, username, owner, file_id, action):
        """Verify whether username may perform action on file_id.

        The verification is recorded in the operation log.
        """
        level = self.get_level(file_id) or DEFAULT_LEVEL
        if level == "private":
            allowed = username == owner
        else:
            allowed = action in LEVEL_ACTIONS.get(level, frozenset())
        log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if allowed else "DENIED",
            action=action,
            permission=level,
            verified=allowed,
        )
        return allowed
