"""User authentication based on config/users.json."""

import hmac

from distributed_fs import settings
from distributed_fs.settings import read_json


def load_users():
    """Return the user table {username: {"password": ...}}."""
    users = read_json(settings.USERS_FILE, settings.DEFAULT_USERS)
    return users if isinstance(users, dict) else {}


def authenticate(username, password):
    """Return True when the username/password pair is valid."""
    record = load_users().get(username)
    if isinstance(record, dict):
        expected = record.get("password")
    else:
        expected = record
    if not isinstance(expected, str):
        return False
    return hmac.compare_digest(expected.encode("utf-8"), str(password).encode("utf-8"))
