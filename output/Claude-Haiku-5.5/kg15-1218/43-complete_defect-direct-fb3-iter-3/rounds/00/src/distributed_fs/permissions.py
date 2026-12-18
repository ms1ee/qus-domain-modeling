"""Permission configuration (config/permissions.json) and access rules.

Levels:
  full      - owner has full control; other users may read, write and delete
  writable  - owner has full control; other users may read and write (not delete)
  readonly  - owner has full control; other users may read only
  private   - only the owner may access the file
"""

import time

from distributed_fs.config import PERMISSIONS_FILE, read_json, write_json
from distributed_fs.locks import locked

RESOURCE = "permissions"


def load_entries():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_entry(identifier):
    entry = load_entries().get(identifier)
    return entry if isinstance(entry, dict) else None


def get_level(identifier):
    entry = get_entry(identifier)
    if entry is None:
        return None
    return entry.get("permission", "private")


def set_entry(identifier, owner, level):
    with locked(RESOURCE, wait=5.0):
        entries = load_entries()
        entries[identifier] = {
            "owner": owner,
            "permission": level,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        write_json(PERMISSIONS_FILE, entries)


def remove_entry(identifier):
    with locked(RESOURCE, wait=5.0):
        entries = load_entries()
        if identifier in entries:
            del entries[identifier]
            write_json(PERMISSIONS_FILE, entries)


def is_allowed(username, owner, level, action):
    """Return True when username may perform action ('read', 'write', 'delete')."""
    if username == owner:
        return True
    level = level or "private"
    if level == "full":
        return action in ("read", "write", "delete")
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False
