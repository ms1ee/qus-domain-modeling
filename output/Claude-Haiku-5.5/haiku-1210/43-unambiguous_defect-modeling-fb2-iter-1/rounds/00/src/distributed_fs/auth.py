"""User authentication against config/users.json."""

import hmac

from distributed_fs import config


def load_users():
    users = config.read_json(config.USERS_FILE, {})
    return users if isinstance(users, dict) else {}


def authenticate(username, password):
    """Return True if the username/password pair matches the user configuration."""
    record = load_users().get(username)
    if not isinstance(record, dict):
        return False
    stored = str(record.get("password", ""))
    return hmac.compare_digest(stored.encode("utf-8"), str(password).encode("utf-8"))
