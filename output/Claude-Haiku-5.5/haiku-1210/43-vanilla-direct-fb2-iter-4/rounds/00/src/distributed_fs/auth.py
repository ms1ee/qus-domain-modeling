"""User authentication based on the configuration file config/users.json."""

from distributed_fs.config import DEFAULT_USERS, USERS_FILE
from distributed_fs.jsonstore import read_json


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else dict(DEFAULT_USERS)


def authenticate(username, password):
    """Return True when the username exists and the password matches."""
    users = load_users()
    if not username or username not in users:
        return False
    stored = users[username]
    if isinstance(stored, dict):
        stored = stored.get("password")
    return stored is not None and str(stored) == str(password)
