"""User identity authentication based on the configuration file config/users.json."""

import hmac

from distributed_fs.config import DEFAULT_USERS, USERS_FILE
from distributed_fs.jsonstore import read_json


def load_users():
    return read_json(USERS_FILE, DEFAULT_USERS)


def authenticate(username, password):
    """Return True when the username/password pair matches the configuration."""
    stored = load_users().get(username)
    if stored is None:
        return False
    return hmac.compare_digest(str(stored).encode("utf-8"), str(password).encode("utf-8"))
