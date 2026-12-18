"""User authentication based on config/users.json."""

import hmac

from distributed_fs.config import DEFAULT_USERS, USERS_FILE, load_json


def load_users():
    data = load_json(USERS_FILE, {})
    users = data.get("users") if isinstance(data, dict) else None
    if not isinstance(users, dict):
        users = DEFAULT_USERS
    return users


def authenticate(username, password):
    """Return (ok, reason)."""
    users = load_users()
    record = users.get(username)
    if not isinstance(record, dict):
        return False, "user not found"
    stored = str(record.get("password", ""))
    if not hmac.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8")):
        return False, "invalid password"
    return True, "authenticated"
