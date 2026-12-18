"""User authentication and permission rules."""
import os

from distributed_fs import settings
from distributed_fs.errors import FSError

# Actions allowed to a non-owner, per permission level.
# The owner of a file always has full access.
RIGHTS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def normalize_permission(value):
    level = str(value).strip().lower()
    level = settings.PERMISSION_ALIASES.get(level, level)
    if level not in settings.PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use writable, readonly, private or shared.")
    return level


def load_users():
    """Return {username: password}. Creates config/users.json with defaults if missing."""
    if not os.path.exists(settings.USERS_FILE):
        settings.save_json(
            settings.USERS_FILE,
            {"users": {name: {"password": pw} for name, pw in settings.DEFAULT_USERS.items()}},
        )
    data = settings.load_json(settings.USERS_FILE, {"users": {}})
    if not isinstance(data, dict):
        data = {"users": {}}
    users = {}
    for name, info in (data.get("users") or {}).items():
        if isinstance(info, dict) and "password" in info:
            users[name] = str(info["password"])
    return users


def authenticate(username, password):
    users = load_users()
    if username not in users:
        raise FSError("User not found.")
    if users[username] != password:
        raise FSError("Incorrect password.")


def has_permission(requester, owner, permission, action):
    """Return True when requester may perform action ('read', 'write', 'delete')."""
    if requester == owner:
        return True
    return action in RIGHTS.get(permission, set())
