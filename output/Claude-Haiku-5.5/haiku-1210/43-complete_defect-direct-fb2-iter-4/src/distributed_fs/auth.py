"""User authentication based on config/users.json."""

from distributed_fs.config import DEFAULT_USERS, USERS_FILE, read_json
from distributed_fs.errors import FSError


def load_users():
    users = read_json(USERS_FILE, DEFAULT_USERS)
    return users if isinstance(users, dict) else dict(DEFAULT_USERS)


def authenticate(username, password):
    """Return the username if the credentials are valid, otherwise raise FSError."""
    users = load_users()
    if username not in users:
        raise FSError("User does not exist.")
    if str(users[username]) != str(password):
        raise FSError("Incorrect password.")
    return username
